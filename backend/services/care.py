"""Everything that changes a dose or logs an entry goes through here: web app, chat and bot alike."""

import json
import logging
import threading
import uuid
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from backend.config import get_settings
from backend.core import doses as D
from backend.core.clock import from_text, local_day, local_text, to_utc_text, utcnow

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

    def set_status(self, dose_id: str, status: str, by: str = "", channel: str = "web", message_id: str = "") -> Optional[Dict]:
        """The one function that changes a dose. Safe to call twice: the second call changes nothing."""
        if status not in D.STATUSES:
            raise ValueError(f"Unknown dose status: {status}")
        with self.lock:
            dose = self.store.get("Dose", dose_id)
            if not dose:
                return None
            before = dose["status"]
            if before == status and (status not in D.ANSWERS or dose.get("by") == by):
                return dose
            if before == status and status in D.ANSWERS:
                return dose  # already answered the same way by someone else: keep who said it first
            now = self.now()
            history = json.loads(dose.get("history") or "[]")
            if before != D.WAITING:
                history.append({"status": before, "by": dose.get("by", ""), "at": dose.get("answered_at", ""), "changed_by": by,
                                "changed_at": to_utc_text(now)})
            answered = status in D.ANSWERS
            dose = self.store.update("Dose", dose_id, {
                "status": status, "by": by if answered else "", "answered_at": to_utc_text(now) if answered else "",
                "channel": channel, "history": json.dumps(history), "next_at": "", "message_id": message_id,
            })
            self._write_dose_event(dose, now)
        for listener in self.on_dose_change:
            try:
                listener(dose, before)
            except Exception:
                logger.exception("A dose was saved, but telling the rest of the app failed")
        return dose

    def _write_dose_event(self, dose: Dict, now: datetime) -> None:
        """One feed line per dose: a corrected answer replaces the old one."""
        entry_id = f"dose:{dose['id']}"
        status = dose["status"]
        if status in (D.WAITING, D.NOT_ASKED):
            self.store.remove_entry(dose["patient_id"], entry_id)
            return
        tz = self.tz(self.store.patient(dose["patient_id"]) or {})
        self.store.put_entry("Event", dose["patient_id"], {
            "id": entry_id, "type": EVENT_TYPE[status], "description": EVENT_WORDS[status].format(m=dose["label"]),
            "timestamp": local_text(now, tz), "alert_level": "low", "logged_by": dose.get("by") or "", "dose_id": dose["id"],
            "message_id": dose.get("message_id") or "",
            "metadata": {"medication": dose["medicine"], "scheduled": dose["time"], "date": dose["date"], "status": status},
        })

    def match(self, patient: Dict, said: str) -> List[Dict]:
        """Unanswered doses that `said` could mean. Exactly one is safe to act on; more must be asked about."""
        meds = {m["name"]: m for m in self.store.medicines(patient["id"])}
        found = D.candidates(self.sync_doses(patient), self.now())
        if D.is_generic(said):
            return found
        return [d for d in found if D.same_medicine(said, {**meds.get(d["medicine"], {}), "medicine": d["medicine"]})]

    def known_medicine(self, patient_id: str, said: str) -> Optional[Dict]:
        return next((m for m in self.store.medicines(patient_id) if D.same_medicine(said, m)), None)

    # ---------- messages and entries ----------

    def keep_message(self, patient_id: str, text: str, by: str, channel: str, external_id: str = "") -> Optional[Dict]:
        """Save exactly what was said, before anyone tries to understand it. None if it was already kept."""
        message = {
            "id": f"tg:{external_id}" if external_id else new_id(), "patient_id": patient_id, "text": text, "by": by or "",
            "channel": channel, "at": to_utc_text(self.now()), "state": "saved", "attempts": 0,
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
