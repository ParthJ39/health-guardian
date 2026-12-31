"""Who is connected on Telegram, who gets the reminders, and who hears about what.

A contact belongs to one patient and one person: the patient, or someone in their care circle.
    invited  -> a link was made        pending -> link opened, "I agree" not tapped yet
    active   -> connected              stopped -> they sent /stop      blocked -> they blocked the bot
"""

import hashlib
import secrets
from datetime import timedelta
from typing import Dict, List, Optional, Tuple

from backend.core.clock import from_text, to_utc_text

LINK_LASTS = timedelta(hours=24)
UPDATES = ("summary", "hour", "none")


def _hash(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()


class Contacts:
    def __init__(self, care):
        self.care, self.store = care, care.store

    def _named(self, contact: Optional[Dict]) -> Optional[Dict]:
        """The patient's contact follows the patient's current name."""
        if contact and contact.get("is_patient"):
            contact["name"] = (self.store.patient(contact["patient_id"]) or contact)["name"]
        return contact

    def get(self, contact_id: str) -> Optional[Dict]:
        return self._named(self.store.get("Contact", contact_id))

    def all(self, patient: Dict) -> List[Dict]:
        return [{**c, "name": patient["name"]} if c.get("is_patient") else c for c in self.store.find("Contact", patient_id=patient["id"])]

    def by_chat(self, chat: str) -> Optional[Dict]:
        found = [c for c in self.store.find("Contact", chat=chat) if c["state"] in ("active", "pending")]
        return self._named(found[0]) if found else None

    def by_key(self, patient: Dict, key: str) -> Optional[Dict]:
        return next((c for c in self.all(patient) if c["key"] == key), None)

    def reminder_contact(self, patient: Dict) -> Optional[Dict]:
        """The one person who gets this patient's reminders, whatever state they are in."""
        return self.get(self.care.contact_id(patient, patient.get("reminders_to") or patient["name"]))

    def gets_reminders(self, contact: Dict) -> bool:
        patient = self.store.patient(contact["patient_id"])
        return self.care.contact_id(patient, patient.get("reminders_to") or patient["name"]) == contact["id"]

    def family(self, patient: Dict) -> List[Dict]:
        """Connected people other than the patient, whose updates the patient has not turned off."""
        return [c for c in self.all(patient) if c["state"] == "active" and not c.get("is_patient") and not c.get("off")]

    # ---------- connecting ----------

    def invite(self, patient: Dict, name: str) -> Tuple[str, str]:
        """A code for a link that works once, for 24 hours. Only its hash is stored."""
        is_patient = name == patient["name"]
        if not is_patient and name not in (patient.get("care_circle") or []):
            raise ValueError(f"{name} is not in the care circle")
        code, until = secrets.token_urlsafe(16), to_utc_text(self.care.now() + LINK_LASTS)
        contact_id = self.care.contact_id(patient, name)
        link = {"code_hash": _hash(code), "code_until": until}
        if self.store.get("Contact", contact_id):
            self.store.update("Contact", contact_id, link)
        else:
            self.store.create("Contact", {"id": contact_id, "patient_id": patient["id"], "name": name, "is_patient": is_patient,
                                          "key": secrets.token_hex(4), "chat": "", "state": "invited", "updates": "summary", "off": False,
                                          "agreed_at": "", **link})
        return code, until

    def open_link(self, code: str, chat: str) -> Tuple[str, Optional[Dict]]:
        """('ok' | 'bad' | 'taken', contact). The code stops working here, whatever they answer next."""
        with self.care.lock:
            found = self.store.find("Contact", code_hash=_hash(code)) if code else []
            if not found or found[0]["code_until"] < to_utc_text(self.care.now()):
                return "bad", None
            contact = found[0]
            current = self.by_chat(chat)
            if current and current["id"] != contact["id"]:
                if current["state"] == "active":
                    return "taken", current
                self.store.update("Contact", current["id"], {"state": "stopped", "chat": ""})
            contact = self.store.update("Contact", contact["id"], {"chat": chat, "state": "pending", "code_hash": "", "code_until": ""})
            return "ok", self._named(contact)

    def agree(self, contact: Dict) -> Dict:
        contact = self.store.update("Contact", contact["id"], {"state": "active", "agreed_at": to_utc_text(self.care.now())})
        if self.gets_reminders(contact):
            self.care.confirm_again(self.store.patient(contact["patient_id"]))
        return self._named(contact)

    def disconnect(self, contact: Dict, state: str = "stopped") -> None:
        self.store.update("Contact", contact["id"], {"state": state, "chat": ""})

    def set_reminders_to(self, patient: Dict, name: str) -> Dict:
        if name != patient["name"] and name not in (patient.get("care_circle") or []):
            raise ValueError(f"{name} is not in the care circle")
        before = self.reminder_contact(patient)
        patient = self.store.update_patient(patient["id"], {"reminders_to": "" if name == patient["name"] else name})
        after = self.reminder_contact(patient)
        if after and after["state"] == "active" and (not before or before["id"] != after["id"]):
            self.care.confirm_again(patient)  # a new person checks the list themselves
        return patient

    def recently_agreed(self, contact: Dict) -> bool:
        return bool(contact.get("agreed_at")) and self.care.now() - from_text(contact["agreed_at"]) < timedelta(hours=1)
