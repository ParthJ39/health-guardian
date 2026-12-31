"""Messages to the family: urgent alerts, the evening summary, and news about unanswered reminders.

Each message is first written down as an Outbox record with an id made from what it is about, so the same
news is never sent twice, and one that fails is tried again for ten minutes.
"""

import json
import logging
from datetime import timedelta
from typing import Dict, List

from backend.bot import texts as T
from backend.bot.channel import Blocked, Unreachable
from backend.core import doses as D
from backend.core.clock import day_before, from_text, hhmm, local_day, to_utc_text
from backend.core.danger import RANK
from backend.core.summary import evening_summary

logger = logging.getLogger(__name__)

KEEP_TRYING = timedelta(minutes=10)
SAME_CONCERN = timedelta(hours=24)
SUMMARY_TIME = "21:30"


class Notifier:
    def __init__(self, care, contacts, channel):
        self.care, self.store, self.contacts, self.channel = care, care.store, contacts, channel

    # ---------- sending ----------

    def tell(self, contact: Dict, key: str, kind: str, text: str, **more) -> str:
        """'sent', 'waiting' (will be tried again), 'failed', or 'known' if this was already handled."""
        item = {"id": f"{key}|{contact['id']}", "patient_id": contact["patient_id"], "contact_id": contact["id"], "name": contact["name"],
                "kind": kind, "text": text, "state": "waiting", "at": to_utc_text(self.care.now()), "message_id": "", "concern": "",
                "level": "", "sender_id": "", "dose_ids": "[]", "followed": False, **more}
        return self._attempt(item) if self.store.create("Outbox", item) else "known"

    def _attempt(self, item: Dict) -> str:
        if not self.store.update("Outbox", item["id"], {"state": "sending"}, state="waiting"):
            return "known"  # another thread has it
        contact = self.contacts.get(item["contact_id"])
        state = "waiting"
        if not self.channel or not contact or contact["state"] != "active":
            state = "failed"
        else:
            try:
                self.channel.send(contact["chat"], item["text"])
                state = "sent"
            except Blocked:
                self.contacts.disconnect(contact, "blocked")
                state = "failed"
            except Unreachable as e:
                logger.warning("A family message did not go out: %s", e)
        if state == "waiting" and self.care.now() - from_text(item["at"]) >= KEEP_TRYING:
            state = "failed"
        self.store.update("Outbox", item["id"], {"state": state})
        return state

    def tick(self, patient: Dict) -> None:
        self._retry(patient)
        self._follow_up(patient)
        self._summary(patient)

    def recover(self) -> None:
        """At start-up: a message caught halfway by a stop is sent again. Twice is better than never."""
        for item in self.store.find("Outbox", state="sending"):
            self.store.update("Outbox", item["id"], {"state": "waiting"})

    def _retry(self, patient: Dict) -> None:
        for item in self.store.find("Outbox", patient_id=patient["id"], state="waiting"):
            if self._attempt(item) == "failed" and item["kind"] == "alert":
                self._tell_sender_it_failed(item)

    def _tell_sender_it_failed(self, item: Dict) -> None:
        sender = self.contacts.get(item["sender_id"]) if item.get("sender_id") else None
        if sender and sender["state"] == "active":
            self.tell(sender, f"failed:{item['id']}", "alert_failed", T.ALERT_FAILED.format(name=T.first(item["name"])))

    # ---------- urgent ----------

    def alert(self, patient_id: str, by: str, level: str, concern: str, message_id: str) -> str:
        """Tell the family at once. Returns the sentence the sender sees, so they never assume help is coming.

        A critical concern always goes out. The same high concern goes to the same person once in 24 hours.
        """
        patient = self.store.patient(patient_id)
        everyone = self.contacts.all(patient)
        sender = next((c for c in everyone if c["name"] == by and c["state"] == "active"), None)
        told, trying, failed, knew = [], [], [], []
        day_ago = to_utc_text(self.care.now() - SAME_CONCERN)
        for c in self.contacts.family(patient):
            if c["name"] == by:
                continue
            before = [o for o in self.store.find("Outbox", since=("at", day_ago), contact_id=c["id"], kind="alert") if o["state"] != "failed"]
            if any(o["message_id"] == message_id and RANK[o["level"]] >= RANK[level] for o in before):
                told.append(c["name"])  # this very message already alerted them
                continue
            if level != "critical" and any(o["concern"] == concern for o in before):
                knew.append(c["name"])
                continue
            key = f"alert:{message_id}:{concern}"
            state = self.tell(c, key, "alert", T.family_alert(patient, by, concern, level), level=level,
                              concern=concern, message_id=message_id, sender_id=(sender or {}).get("id", ""))
            if state == "known":
                state = self.store.get("Outbox", f"{key}|{c['id']}")["state"]
            {"sent": told, "failed": failed}.get(state, trying).append(c["name"])
        lines = [f(names) for f, names in ((T.told, told), (T.knew, knew), (T.trying, trying)) if names]
        lines += [T.ALERT_FAILED.format(name=T.first(n)) for n in failed]
        return " ".join(lines) or T.NOBODY

    def withdraw(self, patient_id: str, message_id: str, by: str) -> None:
        """The sender said the message was wrong. The same people hear it, and are still asked to check."""
        patient = self.store.patient(patient_id)
        for o in self.store.find("Outbox", patient_id=patient_id, kind="alert", message_id=message_id):
            contact = self.contacts.get(o["contact_id"])
            if o["state"] == "waiting":
                self.store.update("Outbox", o["id"], {"state": "withdrawn"})
            elif o["state"] == "sent" and contact and contact["state"] == "active":
                self.tell(contact, f"withdrawn:{message_id}", "withdrawn", T.alert_withdrawn(patient, by))

    # ---------- medicines ----------

    def no_reply(self, patient: Dict, group: List[Dict]) -> None:
        if self.care.now() - from_text(group[0]["due"]) > timedelta(hours=6):
            return  # old news after the backend was off; the summary has it
        for c in self._other_family(patient):
            if c.get("updates") == "hour":
                self.tell(c, f"no-reply:{group[0]['due']}", "no_reply", T.no_reply(patient, group), dose_ids=json.dumps([d["id"] for d in group]))

    def _follow_up(self, patient: Dict) -> None:
        """Those who were told 'no reply' hear once when the answer comes."""
        day_ago = to_utc_text(self.care.now() - timedelta(hours=25))
        for o in self.store.find("Outbox", since=("at", day_ago), patient_id=patient["id"], kind="no_reply", state="sent", followed=False):
            doses = [d for d in (self.store.get("Dose", i) for i in json.loads(o["dose_ids"])) if d]
            if not doses or any(d["status"] not in D.ANSWERS for d in doses):
                continue
            self.store.update("Outbox", o["id"], {"followed": True})
            contact = self.contacts.get(o["contact_id"])
            if contact and any(d["by"] != contact["name"] for d in doses):
                self.tell(contact, f"follow-up:{o['id']}", "follow_up", T.follow_up(patient, doses))

    def trouble(self, patient: Dict) -> None:
        """Reminders exist but are not reaching anyone. Once a day."""
        contact = self.contacts.reminder_contact(patient)
        if not contact or contact["state"] == "invited":
            return
        today = local_day(self.care.now(), self.care.tz(patient))
        for c in self._other_family(patient):
            self.tell(c, f"trouble:{today}", "trouble", T.trouble(patient, contact))

    def disputed(self, patient: Dict, by: Dict, names: List[str], prompt_id: str) -> None:
        for c in self.contacts.family(patient):
            if c["id"] != by["id"]:
                self.tell(c, f"disputed:{prompt_id}", "disputed", T.disputed(patient, by["name"], names))

    def _other_family(self, patient: Dict) -> List[Dict]:
        return [c for c in self.contacts.family(patient) if not self.contacts.gets_reminders(c)]

    def _summary(self, patient: Dict) -> None:
        now, tz = self.care.now(), self.care.tz(patient)
        if hhmm(now, tz) < (patient.get("summary_time") or SUMMARY_TIME):
            return
        today = local_day(now, tz)
        wanted = [c for c in self.contacts.family(patient) if c.get("updates") != "none"]
        wanted = [c for c in wanted if not self.store.get("Outbox", f"summary:{today}|{c['id']}")]
        if not wanted:
            return
        week_ago = day_before(today, 6)
        entries = [e for e in self.store.entries(patient["id"]) if e["timestamp"][:10] >= week_ago]
        text = evening_summary(T.first(patient["name"]), today, self.care.doses_between(patient, today, today), entries)
        for c in wanted:
            self.tell(c, f"summary:{today}", "summary", text)
