"""The clock. Every half minute, for each patient: ask what is due, ask again, or close what nobody answered.

All state is on the dose records, so stopping and starting the backend neither repeats nor forgets a reminder.
Rules, in order:
    due, not asked, at most 60 minutes late -> ask (if someone is connected and confirmed this medicine)
    due, not asked, later than that         -> "not asked"
    asked, 30 minutes without an answer     -> ask once more
    asked twice, 30 more minutes            -> "no reply"   (never "missed")
"""

import json
import logging
from collections import defaultdict
from datetime import timedelta
from typing import Dict, List, Optional

from backend.bot.channel import Blocked, Unreachable
from backend.bot.prompts import ASK_AGAIN_AFTER
from backend.core import doses as D
from backend.core.clock import from_text, hhmm, to_utc_text
from backend.core.doses import describe, label

logger = logging.getLogger(__name__)

MAX_ASKS = 2
SETTLE = timedelta(seconds=60)  # a person entering five medicines gets one message, not five
READY = ("yes", "change_pending", "change_disputed")  # there is a schedule the person has agreed to


class Reminders:
    def __init__(self, care, contacts, prompts, notifier=None):
        self.care, self.store, self.contacts, self.prompts, self.notifier = care, care.store, contacts, prompts, notifier

    def tick(self) -> None:
        for patient in self.store.patients():
            for step in (self._doses, self._confirm, self._tidy) + ((self.notifier.tick,) if self.notifier else ()):
                try:
                    step(patient)
                except Exception:
                    logger.exception("A reminder step failed; the next one is in half a minute")

    def _reachable(self, patient: Dict) -> Optional[Dict]:
        contact = self.contacts.reminder_contact(patient)
        return contact if self.prompts.channel and contact and contact["state"] == "active" else None

    # ---------- doses ----------

    def _doses(self, patient: Dict) -> None:
        now, contact = self.care.now(), self._reachable(patient)
        ready = {m["name"] for m in self.store.medicines(patient["id"]) if m.get("confirm") in READY}
        ask, no_reply, unreached = defaultdict(list), defaultdict(list), []
        with self.care.lock:
            for d in self.care.sync_doses(patient):
                late = now - from_text(d["due"])
                if d["status"] != D.WAITING or late < timedelta(0):
                    continue
                if not d.get("asks") and not d.get("laters"):
                    if late > D.LATE_AFTER:
                        self.care.set_status(d["id"], D.NOT_ASKED, channel="system")
                        if d["medicine"] in ready:
                            unreached.append(d)
                    elif contact and d["medicine"] in ready:
                        ask[d["due"], ""].append(d)
                    continue
                next_at = from_text(d["next_at"]) if d.get("next_at") else now
                if now < next_at:
                    continue
                forgotten = now - next_at > D.LATE_AFTER or (not d.get("next_at") and late > D.LATE_AFTER)  # the backend was off
                if not contact:
                    self.care.set_status(d["id"], D.NOT_ASKED, channel="system")
                    unreached.append(d)
                elif forgotten or d.get("asks", 0) >= MAX_ASKS:
                    self.care.set_status(d["id"], D.NO_REPLY, channel="system")
                    no_reply[d["due"]].append(d)
                else:
                    ask[d["due"], "again" if d.get("asks") else "later"].append(d)
        for (_, mode), group in sorted(ask.items()):
            self._ask(patient, contact, group, mode)
        if self.notifier:
            for group in no_reply.values():
                self.notifier.no_reply(patient, group)
            if any(now - from_text(d["due"]) < timedelta(hours=3) for d in unreached):
                self.notifier.trouble(patient)

    def _ask(self, patient: Dict, contact: Dict, group: List[Dict], mode: str) -> None:
        """Marked as asked before sending: a crash in between can delay a reminder, never repeat it."""
        due_again = to_utc_text(self.care.now() + ASK_AGAIN_AFTER)
        marked = []
        with self.care.lock:
            for d in group:
                if self.store.update("Dose", d["id"], {"asks": d.get("asks", 0) + 1, "next_at": due_again}, status=D.WAITING, asks=d.get("asks", 0)):
                    marked.append(d)
        if not marked:
            return
        ids = [d["id"] for d in marked]
        try:
            prompt = self.prompts.send(patient, contact, "doses", ids, mode=mode)
        except (Unreachable, Blocked) as e:
            logger.warning("A reminder did not go out: %s", e)
            for d in marked:
                self.store.update("Dose", d["id"], {"asks": d.get("asks", 0), "next_at": d.get("next_at") or ""}, status=D.WAITING)
            if isinstance(e, Blocked):
                self.contacts.disconnect(contact, "blocked")
            return
        self.prompts.replace_older(patient["id"], ids, keep=prompt["id"])
        if any((self.store.get("Dose", i) or {}).get("status") != D.WAITING for i in ids):
            self.prompts.redraw(prompt)  # answered in the web app while this was on its way

    # ---------- is the medicine list right? ----------

    def _confirm(self, patient: Dict) -> None:
        contact = self._reachable(patient)
        if not contact:
            return
        now, tz = self.care.now(), self.care.tz(patient)
        if not "08:00" <= hhmm(now, tz) < "21:00" and not self.contacts.recently_agreed(contact):
            return
        yesterday = to_utc_text(now - timedelta(hours=24))
        waiting = [m for m in self.store.medicines(patient["id"]) if m.get("active") is not False
                   and m.get("confirm") in ("pending", "change_pending") and (m.get("confirm_asked") or "") <= yesterday]
        if not waiting:
            return
        newest = max((m.get("changed_at") or "" for m in waiting), default="")
        if newest and now - from_text(newest) < SETTLE and not self.contacts.recently_agreed(contact):
            return
        items = [self._item(m) for m in waiting]
        for m in waiting:
            self.store.set_medicine(patient["id"], m["name"], {"confirm_asked": to_utc_text(now)})
        older = self.store.find("Prompt", patient_id=patient["id"], kind="confirm", state="open")
        try:
            self.prompts.send(patient, contact, "confirm", items)
        except (Unreachable, Blocked) as e:
            for m in waiting:
                self.store.set_medicine(patient["id"], m["name"], {"confirm_asked": m.get("confirm_asked") or ""})
            if isinstance(e, Blocked):
                self.contacts.disconnect(contact, "blocked")
            return
        asked = {i["name"] for i in items}
        for p in older:
            if {i["name"] for i in json.loads(p["items"])} <= asked:
                self.store.update("Prompt", p["id"], {"state": "replaced"})
                self.prompts.redraw({**p, "state": "replaced"})

    @staticmethod
    def _item(med: Dict) -> Dict:
        def words(m: Dict) -> str:
            return ", ".join(x for x in (m.get("dosage"), "stop taking it" if m.get("active") is False else describe(m)) if x)
        change = json.loads(med.get("pending") or "{}")
        return {"name": med["name"], "label": label(med), "words": words({**med, **change}), "was": words(med) if change else "",
                "by": med.get("added_by") or "", "changed_at": med.get("changed_at") or ""}

    # ---------- housekeeping ----------

    def _tidy(self, patient: Dict) -> None:
        now = self.care.now()
        for p in self.store.find("Prompt", patient_id=patient["id"]):
            age = now - from_text(p["at"])
            if age > timedelta(days=7):
                self.store.delete("Prompt", p["id"])
            elif p["state"] == "open" and p["kind"] == "doses" and age > timedelta(hours=26):
                self.store.update("Prompt", p["id"], {"state": "expired"})
