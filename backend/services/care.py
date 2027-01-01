"""Everything that changes a dose or logs an entry goes through here: web app, chat and bot alike."""

import json
import logging
import threading
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from backend.config import get_settings
from backend.core import doses as D
from backend.core.clock import day_before, from_text, local_day, local_text, to_utc_text, utcnow

logger = logging.getLogger(__name__)

EVENT_TYPE = {
    D.TAKEN: "medication_taken", D.SKIPPED: "medication_skipped", D.NOT_SURE: "medication_not_sure",
    D.NO_REPLY: "medication_no_reply", D.NOT_ASKED: "medication_not_asked",
}
EVENT_WORDS = {
    D.TAKEN: "Took {m}", D.SKIPPED: "Skipped {m}", D.NOT_SURE: "Not sure about {m}",
    D.NO_REPLY: "No reply about {m}", D.NOT_ASKED: "Not asked about {m}",
}


def new_id() -> str:
    return uuid.uuid4().hex[:12]


class AlreadyListed(ValueError):
    pass


class CareService:
    def __init__(self, store, now: Callable[[], datetime] = utcnow):
        self.store = store
        self.now = now
        self.lock = threading.RLock()  # one process; keeps a tap and a reminder from crossing
        self.on_dose_change: List[Callable[[Dict, str], None]] = []  # (dose, previous status)

    def tz(self, patient: Dict) -> str:
        return patient.get("timezone") or get_settings().default_timezone

    # ---------- dose records ----------

    def sync_doses(self, patient: Dict) -> List[Dict]:
        """Make sure today's dose records match the schedule, and fill in days the backend was off.

        Doses already answered or already asked stay as they were.
        """
        now, tz, pid = self.now(), self.tz(patient), patient["id"]
        with self.lock:
            days = D.days_to_prepare(now, tz)
            have = {d["id"]: d for d in self.store.find("Dose", since=("date", days[0]), patient_id=pid)}
            wanted: Dict[str, Dict] = {}
            for med in self.store.medicines(pid):
                for day in days:
                    for dose in D.planned(pid, med, day, tz):
                        wanted[dose["id"]] = dose
            for dose_id, dose in wanted.items():
                old = have.get(dose_id)
                if old is None:
                    self.store.create("Dose", dose)
                    have[dose_id] = dose
                elif self._untouched(old, now) and (old.get("dosage"), old.get("label")) != (dose["dosage"], dose["label"]):
                    changes = {"dosage": dose["dosage"], "label": dose["label"]}
                    have[dose_id] = self.store.update("Dose", dose_id, changes) or old
            for dose_id, old in list(have.items()):
                if dose_id not in wanted and self._untouched(old, now):
                    self.store.delete("Dose", dose_id)
                    del have[dose_id]
            return sorted(have.values(), key=lambda d: (d["due"], d["medicine"]))

    @staticmethod
    def _untouched(dose: Dict, now: datetime) -> bool:
        return dose["status"] == D.WAITING and not dose.get("asks") and not dose.get("laters") and from_text(dose["due"]) > now

    def doses_between(self, patient: Dict, first_day: str, last_day: str) -> List[Dict]:
        self.sync_doses(patient)
        found = self.store.find("Dose", since=("date", first_day), patient_id=patient["id"])
        return sorted((d for d in found if d["date"] <= last_day), key=lambda d: (d["due"], d["medicine"]))

    def set_status(self, dose_id: str, status: str, by: str = "", channel: str = "web", message_id: str = "",
                   at: Optional[datetime] = None) -> Optional[Dict]:
        """The one function that changes a dose. Safe to call twice: the second call changes nothing.

        `at` is when the person said it, if that was earlier. The dose and its feed line are saved together or not at all.
        """
        if status not in D.STATUSES:
            raise ValueError(f"Unknown dose status: {status}")
        with self.lock:
            dose = self.store.get("Dose", dose_id)
            if not dose:
                return None
            before = dose["status"]
            if before == status:  # already answered this way, maybe by someone else: keep who said it first
                if status in D.ANSWERS and not self.store.entries(dose["patient_id"], id=f"dose:{dose_id}"):
                    self.store.save_dose(dose, self._dose_entry(dose, from_text(dose["answered_at"])))
                return dose
            now = at or self.now()
            history = json.loads(dose.get("history") or "[]")
            if before != D.WAITING:
                history.append({"status": before, "by": dose.get("by", ""), "at": dose.get("answered_at", ""), "changed_by": by,
                                "changed_at": to_utc_text(self.now())})
            answered = status in D.ANSWERS
            dose = {
                **dose, "status": status, "by": by if answered else "", "answered_at": to_utc_text(now) if answered else "",
                "channel": channel, "history": json.dumps(history), "next_at": "", "message_id": message_id,
            }
            self.store.save_dose(dose, self._dose_entry(dose, now))
        for listener in self.on_dose_change:
            try:
                listener(dose, before)
            except Exception:
                logger.exception("A dose was saved, but telling the rest of the app failed")
        return dose

    def _dose_entry(self, dose: Dict, at: datetime) -> Optional[Dict]:
        """One feed line per dose: a corrected answer replaces the old one. None: this status has no line."""
        status = dose["status"]
        if status in (D.WAITING, D.NOT_ASKED):
            return None
        tz = self.tz(self.store.patient(dose["patient_id"]) or {})
        return {
            "id": f"dose:{dose['id']}", "type": EVENT_TYPE[status], "description": EVENT_WORDS[status].format(m=dose["label"]),
            "timestamp": local_text(at, tz), "alert_level": "low", "logged_by": dose.get("by") or "", "dose_id": dose["id"],
            "message_id": dose.get("message_id") or "",
            "metadata": {"medication": dose["medicine"], "scheduled": dose["time"], "date": dose["date"], "status": status},
        }

    def match(self, patient: Dict, said: str, at: Optional[datetime] = None, yesterday: bool = False, message_id: str = "") -> List[Dict]:
        """Doses that `said` could mean, open when it was said. Exactly one is safe to act on; more must be asked about.

        `at` is when the message was written: one that is read late is still about the day it was written.
        """
        meds, at, doses = {m["name"]: m for m in self.store.medicines(patient["id"])}, at or self.now(), self.sync_doses(patient)
        if yesterday:
            day = day_before(local_day(at, self.tz(patient)))
            found = sorted((d for d in doses if d["date"] == day and D.was_open(d, at, message_id)), key=lambda d: d["due"])
        else:
            found = D.candidates(doses, at, message_id)
        if D.is_generic(said):
            return found
        return [d for d in found if D.same_medicine(said, {**meds.get(d["medicine"], {}), "medicine": d["medicine"]})]

    def known_medicine(self, patient_id: str, said: str) -> Optional[Dict]:
        return next((m for m in self.store.medicines(patient_id) if D.same_medicine(said, m)), None)

    # ---------- medicines ----------

    def add_medicine(self, patient: Dict, data: Dict, by: str = "") -> Dict:
        """Add a medicine. It is asked about only after the person getting reminders confirms it."""
        problem = D.validate_schedule(data)
        if problem:
            raise ValueError(problem)
        taken = {m["name"].lower(): m for m in self.store.medicines(patient["id"])}
        name = " ".join((data.get("name") or "").split())
        if not name:
            raise ValueError("Enter the medicine name")
        if name.lower() in taken:
            # The same brand in another strength is a second medicine: "Thyronorm" and "Thyronorm 25 mcg".
            stronger = f"{name} {data.get('strength') or data.get('dosage') or ''}".strip()
            if (data.get("dosage") or "") == (taken[name.lower()].get("dosage") or "") or stronger.lower() in taken:
                raise AlreadyListed(f"{name} is already on the list. Edit it instead.")
            name = stronger
        now = to_utc_text(self.now())
        med = self.store.add_medicine(patient["id"], {**data, "name": name, "active": True, "added_by": by, "confirm": "pending",
                                                      "effective_from": now, "changed_at": now})
        self.sync_doses(patient)
        return med

    def change_medicine(self, patient: Dict, name: str, changes: Dict, by: str = "") -> Optional[Dict]:
        """Change a medicine.

        If someone gets reminders and had confirmed the old schedule, a new schedule waits for their yes and the
        old one keeps running. Everything else, such as a brand swap or the doctor's name, applies at once.
        """
        med = next((m for m in self.store.medicines(patient["id"]) if m["name"] == name), None)
        if not med:
            return None
        waiting = json.loads(med.get("pending") or "{}")
        changes = {k: v for k, v in changes.items() if v != med.get(k) or k in waiting}
        problem = D.validate_schedule({**med, **changes})
        if problem:
            raise ValueError(problem)
        schedule = {k: v for k, v in changes.items() if k in D.SCHEDULE_FIELDS}
        rest = {k: v for k, v in changes.items() if k not in D.SCHEDULE_FIELDS}
        now = to_utc_text(self.now())
        if schedule:
            if med.get("confirm") in ("yes", "change_pending", "change_disputed") and self.reminders_on(patient):
                rest.update(pending=json.dumps({**waiting, **schedule}), confirm="change_pending", changed_at=now, confirm_asked="", added_by=by)
            else:
                rest.update(schedule, pending="", confirm="pending", effective_from=now, changed_at=now, confirm_asked="", added_by=by)
        elif med.get("confirm") == "disputed":
            rest.update(confirm="pending", confirm_asked="", changed_at=now)  # saving it again asks again
        updated = self.store.set_medicine(patient["id"], name, rest) if rest else med
        self.sync_doses(patient)
        return updated

    def confirm_medicine(self, patient: Dict, name: str, ok: bool, by: str = "") -> Optional[Dict]:
        """The answer to 'Is this right?'. Yes starts reminders; no keeps things as they were and tells the family."""
        med = next((m for m in self.store.medicines(patient["id"]) if m["name"] == name), None)
        if not med:
            return None
        if ok:
            changes = {"confirm": "yes", "confirmed_by": by, "pending": "", "confirm_note": ""}
            if med.get("pending"):
                changes.update(json.loads(med["pending"]), effective_from=to_utc_text(self.now()))
        else:
            # A disputed change leaves the confirmed schedule running; a disputed medicine is never asked about.
            changes = {"confirm": "change_disputed" if med.get("pending") else "disputed", "confirm_note": f"{by or 'They'} said this is not right"}
        med = self.store.set_medicine(patient["id"], name, changes)
        self.sync_doses(patient)
        return med

    def confirm_again(self, patient: Dict) -> None:
        """Someone new gets the reminders, so they check the whole list. Changes that were waiting apply now."""
        for med in self.store.medicines(patient["id"]):
            waiting = json.loads(med.get("pending") or "{}")
            self.store.set_medicine(patient["id"], med["name"], {
                **waiting, **({"effective_from": to_utc_text(self.now())} if waiting else {}),
                "pending": "", "confirm": "pending", "confirm_asked": "", "changed_at": to_utc_text(self.now())})
        self.sync_doses(patient)

    @staticmethod
    def contact_id(patient: Dict, name: str) -> str:
        return f"{patient['id']}|{'' if name == patient['name'] else name}"

    def reminders_on(self, patient: Dict) -> bool:
        """Is someone connected who gets the reminders?"""
        contact = self.store.get("Contact", self.contact_id(patient, patient.get("reminders_to") or patient["name"]))
        return bool(contact) and contact["state"] == "active"

    # ---------- messages and entries ----------

    def keep_message(self, patient_id: str, text: str, by: str, channel: str, external_id: str = "",
                     at: Optional[datetime] = None) -> Optional[Dict]:
        """Save exactly what was said, before anyone tries to understand it. None if it was already kept.

        `at` is when it was written, if it reached us later.
        """
        message = {
            "id": f"tg:{external_id}" if external_id else new_id(), "patient_id": patient_id, "text": text, "by": by or "",
            "channel": channel, "at": to_utc_text(min(at or self.now(), self.now())), "state": "saved", "attempts": 0,
        }
        return message if self.store.create("Message", message) else None

    def log_event(self, patient: Dict, kind: str, description: str, by: str = "", level: str = "low",
                  metadata: Optional[Dict[str, Any]] = None, message_id: str = "", entry_id: str = "", at: Optional[datetime] = None) -> str:
        entry_id = entry_id or new_id()
        self.store.put_entry("Event", patient["id"], {
            "id": entry_id, "type": kind, "description": description, "timestamp": local_text(at or self.now(), self.tz(patient)),
            "alert_level": level, "logged_by": by or "", "metadata": metadata or {}, "message_id": message_id,
        })
        return entry_id

    def log_symptom(self, patient: Dict, symptom: Dict, text: str, by: str = "", message_id: str = "", at: Optional[datetime] = None) -> str:
        entry_id = new_id()
        self.store.put_entry("Symptom", patient["id"], {
            "id": entry_id, "name": symptom["name"], "severity": symptom.get("severity") or "moderate", "description": text,
            "context": symptom.get("context") or "", "duration": symptom.get("duration") or "unknown",
            "timestamp": local_text(at or self.now(), self.tz(patient)), "logged_by": by or "", "message_id": message_id,
        })
        return entry_id

    def clear_entries(self, message: Dict) -> None:
        """Before reading a message again: drop what an earlier, failed try left behind. Doses keep their own line."""
        for entry in self.store.entries(message["patient_id"], message_id=message["id"]):
            if not entry.get("dose_id"):
                self.store.remove_entry(message["patient_id"], entry["id"])

    def undo_message(self, message_id: str, by: str) -> bool:
        """'That's wrong': remove what a message created, reopen doses it answered, keep the words."""
        with self.lock:
            message = self.store.get("Message", message_id)
            if not message or message["state"] == "corrected":
                return False
            patient_id = message["patient_id"]
            for entry in self.store.entries(patient_id, message_id=message_id):
                if entry.get("dose_id"):
                    self.set_status(entry["dose_id"], D.WAITING, by)
                else:
                    self.store.remove_entry(patient_id, entry["id"])
            self.store.update("Message", message_id, {"state": "corrected", "corrected_by": by, "corrected_at": to_utc_text(self.now())})
            return True


_care: Optional[CareService] = None


def get_care() -> CareService:
    global _care
    if _care is None:
        from backend.services.care_store import get_care_store
        _care = CareService(get_care_store())
    return _care
