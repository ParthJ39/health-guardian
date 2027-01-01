"""Messages with buttons, and what a tap on them means.

Every such message is a Prompt in the database, so a restart forgets nothing. `render` works out the words
and buttons from the current dose records, so a message can be redrawn whenever something changes elsewhere.
Button data is "p:<prompt id>:<action>[:<index>]".
"""

import json
import logging
import threading
from datetime import timedelta
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.bot import texts as T
from backend.bot.channel import Blocked, Unreachable
from backend.core import doses as D
from backend.core.clock import from_text, hhmm, local_day, to_utc_text
from backend.services.care import new_id

logger = logging.getLogger(__name__)

ASK_AGAIN_AFTER = timedelta(minutes=30)
MAX_LATERS = 2
CHANNEL = "telegram"


def put_off(dose: Dict) -> bool:
    """They tapped Later, and it is not time to ask again yet."""
    return dose["status"] == D.WAITING and bool(dose.get("laters")) and not dose.get("asks")


class Prompts:
    def __init__(self, care, contacts, channel, notifier=None, later: Callable = lambda f, *a: f(*a)):
        self.care, self.store, self.contacts, self.channel, self.notifier = care, care.store, contacts, channel, notifier
        self.later = later  # runs message edits without holding up the web app
        self._tapping = threading.local()

    # ---------- sending ----------

    def send(self, patient: Dict, contact: Dict, kind: str, items: List[Any], **more) -> Dict:
        """Raises Unreachable or Blocked, leaving nothing behind."""
        prompt = {"id": new_id()[:8], "patient_id": patient["id"], "contact_id": contact["id"], "chat": contact["chat"], "message": "",
                  "kind": kind, "items": json.dumps(items), "view": "ask", "selected": "[]", "at_item": 0, "state": "open",
                  "at": to_utc_text(self.care.now()), **more}
        self.store.create("Prompt", prompt)
        try:
            prompt["message"] = self.channel.send(contact["chat"], *self.render(prompt))
        except (Unreachable, Blocked):
            self.store.delete("Prompt", prompt["id"])
            raise
        self.store.update("Prompt", prompt["id"], {"message": prompt["message"]})
        return prompt

    def redraw(self, prompt: Dict) -> None:
        if not self.channel or not prompt.get("message"):
            return
        try:
            self.channel.edit(prompt["chat"], prompt["message"], *self.render(prompt))
        except (Unreachable, Blocked) as e:
            logger.warning("Could not update a message: %s", e)

    def open_with(self, patient_id: str, dose_ids: List[str]) -> List[Dict]:
        return [p for p in self.store.find("Prompt", patient_id=patient_id, kind="doses", state="open")
                if set(json.loads(p["items"])) & set(dose_ids)]

    def replace_older(self, patient_id: str, dose_ids: List[str], keep: str) -> None:
        for p in self.open_with(patient_id, dose_ids):
            if p["id"] != keep:
                self.store.update("Prompt", p["id"], {"state": "replaced"})
                self.redraw({**p, "state": "replaced"})

    def dose_changed(self, dose: Dict, before: str) -> None:
        """Someone answered elsewhere (web app, a typed message): bring open messages up to date."""
        if not self.channel or dose["status"] == D.NO_REPLY:
            return
        for p in self.open_with(dose["patient_id"], [dose["id"]]):
            if p["id"] != getattr(self._tapping, "prompt", None):
                self.later(self._redraw_latest, p["id"])

    def _redraw_latest(self, prompt_id: str) -> None:
        prompt = self.store.get("Prompt", prompt_id)
        if prompt and prompt["state"] == "open":
            self.redraw(prompt)

    # ---------- drawing ----------

    def _doses(self, prompt: Dict) -> List[Dict]:
        return [d for d in (self.store.get("Dose", i) for i in json.loads(prompt["items"])) if d]

    @staticmethod
    def _still_open(doses: List[Dict]) -> List[Dict]:
        return [d for d in doses if d["status"] in D.UNANSWERED and not put_off(d)]

    def render(self, prompt: Dict) -> Tuple[str, List]:
        return getattr(self, f"_render_{prompt['kind']}")(prompt)

    @staticmethod
    def _b(prompt: Dict, words: str, action: str, index: Optional[int] = None) -> Tuple[str, str]:
        return words, f"p:{prompt['id']}:{action}" + ("" if index is None else f":{index}")

    def _render_doses(self, prompt: Dict) -> Tuple[str, List]:
        patient, contact = self.store.patient(prompt["patient_id"]), self.contacts.get(prompt["contact_id"])
        doses, view, tz = self._doses(prompt), prompt["view"], self.care.tz(self.store.patient(prompt["patient_id"]))
        b = lambda words, action, i=None: self._b(prompt, words, action, i)  # noqa: E731
        if not doses:
            return T.OLD_BUTTON, []
        if prompt["state"] == "replaced":
            return f"{T.answered(doses, tz)}\n\n{T.ASKED_AGAIN}", []
        waiting = self._still_open(doses)
        index = {d["id"]: i for i, d in enumerate(doses)}
        can_wait = all(d["status"] == D.WAITING and d.get("laters", 0) < MAX_LATERS for d in waiting)

        if view == "change" and len(doses) > 1:
            return T.CHANGE_WHICH, [[b(f"{T.MARK[d['status']]} {d['label']}", "fix", i)] for i, d in enumerate(doses)] + [[b(T.B_BACK, "back")]]
        if view in ("change", "fix"):
            i = prompt["at_item"] if view == "fix" else 0
            return f"{doses[i]['label']}, {doses[i]['time']}:", [
                [b(T.B_TAKEN, "set-taken", i), b(T.B_SKIPPED, "set-skipped", i)], [b(T.B_NOT_SURE, "set-not_sure", i), b(T.B_BACK, "back")]]
        if waiting and view == "ask":
            food = {m["name"]: m.get("food") or "" for m in self.store.medicines(prompt["patient_id"])}
            later = [b(T.B_LATER, "later")] if can_wait else []
            if len(waiting) == 1:
                i = index[waiting[0]["id"]]
                buttons = [[b(T.B_TAKEN, "taken", i)] + later, [b(T.B_SKIP, "skipped", i)]]
            else:
                buttons = [[b(T.B_ALL, "all"), b(T.B_SOME, "some")], later + [b(T.B_SKIP, "none")]]
            return T.reminder(patient, contact, waiting, food, prompt.get("mode", "")), buttons
        if waiting and view == "pick":
            chosen = json.loads(prompt["selected"])
            return T.pick(doses), [[b(f"{'✓' if index[d['id']] in chosen else '○'} {d['label']}", "tick", index[d["id"]])] for d in waiting] + [
                [b(T.B_DONE, "done")]]
        if waiting and view == "one":
            dose = waiting[0]
            i = index[dose["id"]]
            later = [b(T.B_LATER, "later", i)] if dose["status"] == D.WAITING and dose.get("laters", 0) < MAX_LATERS else []
            return T.about_one(dose), [[b(T.B_TAKEN, "taken", i)] + later, [b(T.B_SKIPPED, "skipped", i), b(T.B_NOT_SURE, "not_sure", i)]]
        buttons = [[b(T.B_CHANGE, "change")]]
        if contact and contact.get("is_patient"):
            buttons.append([(T.B_BOTHERING, "say")])
        return T.answered(doses, tz, self._next_time(patient, tz)), buttons

    def _next_time(self, patient: Dict, tz: str) -> str:
        now, today = self.care.now(), local_day(self.care.now(), tz)
        asked_about = {m["name"] for m in self.store.medicines(patient["id"]) if m.get("confirm") in ("yes", "change_pending", "change_disputed")}
        moments = [d["due"] for d in self.store.find("Dose", patient_id=patient["id"], date=today)
                   if d["status"] == D.WAITING and d["medicine"] in asked_about and from_text(d["due"]) > now]
        return hhmm(from_text(min(moments)), tz) if moments else ""

    def _render_confirm(self, prompt: Dict) -> Tuple[str, List]:
        items, chosen = json.loads(prompt["items"]), json.loads(prompt["selected"])
        b = lambda words, action, i=None: self._b(prompt, words, action, i)  # noqa: E731
        if prompt["state"] == "replaced":
            return T.ASKED_AGAIN, []
        if prompt["view"] == "pick":
            return T.CONFIRM_WHICH, [[b(f"{'✗' if i in chosen else '○'} {it['label']}", "tick", i)] for i, it in enumerate(items)] + [
                [b(T.B_DONE, "done"), b(T.B_BACK, "back")]]
        return (T.confirm_list(self.store.patient(prompt["patient_id"]), self.contacts.get(prompt["contact_id"]), items),
                [[b(T.B_RIGHT, "right")], [b(T.B_WRONG, "wrong")]])

    def _today(self, prompt: Dict) -> str:
        return local_day(self.care.now(), self.care.tz(self.store.patient(prompt["patient_id"])))

    def _render_which(self, prompt: Dict) -> Tuple[str, List]:
        doses, today = self._doses(prompt), self._today(prompt)
        return T.which(prompt["status"]), [[self._b(prompt, T.dose_button(d, today), "it", i)] for i, d in enumerate(doses)] + [
            [self._b(prompt, T.B_ALL_OF_THEM, "all"), self._b(prompt, T.B_NONE, "none")]]

    def _render_consent(self, prompt: Dict) -> Tuple[str, List]:
        names = T.join([T.first(c["name"]) for c in self._others(prompt)])
        return f"{T.PRIVATE}\n\n{T.CONSENT.format(names=names)}", [[self._b(prompt, T.B_YES, "yes"), self._b(prompt, T.B_NO, "no")]]

    def _others(self, prompt: Dict) -> List[Dict]:
        return [c for c in self.contacts.family(self.store.patient(prompt["patient_id"])) if c["id"] != prompt["contact_id"]]

    # ---------- taps ----------

    def tap(self, contact: Dict, prompt_id: str, action: str, index: int) -> str:
        """Apply one tap and redraw the message. Returns the few words Telegram shows on the button."""
        prompt = self.store.get("Prompt", prompt_id)
        if not prompt or prompt["contact_id"] != contact["id"] or prompt["chat"] != contact["chat"] or prompt["state"] != "open":
            return T.OLD_BUTTON
        self._tapping.prompt = prompt_id
        try:
            if prompt["kind"] == "doses":
                return self._tap_doses(prompt, contact, action, index)
            return getattr(self, f"_tap_{prompt['kind']}")(prompt, contact, action, index)
        finally:
            self._tapping.prompt = None

    def _save(self, prompt: Dict, **changes) -> Dict:
        return self.store.update("Prompt", prompt["id"], changes) or {**prompt, **changes}

    def _finish(self, prompt: Dict, words: str, buttons: Optional[List] = None) -> str:
        self._save(prompt, state="answered")
        try:
            self.channel.edit(prompt["chat"], prompt["message"], words, buttons)
        except (Unreachable, Blocked) as e:
            logger.warning("Could not update a message: %s", e)
        return ""

    def _tap_doses(self, prompt: Dict, contact: Dict, action: str, index: int) -> str:
        with self.care.lock:  # a reminder must not go out halfway through an answer
            doses = self._doses(prompt)
            if not doses or not D.can_answer(doses[0], self.care.now()):
                self._save(prompt, state="expired")
                return T.TOO_LATE
            if index >= len(doses) or (index < 0 and action in ("tick", "taken", "skipped", "not_sure", "fix") or index < 0 and action.startswith("set-")):
                return T.OLD_BUTTON
            waiting = self._still_open(doses)
            changes: Dict[str, Any] = {}

            def answer(chosen: List[Dict], status: str):
                for d in chosen:
                    self.care.set_status(d["id"], status, contact["name"], CHANNEL)

            if action == "all":
                answer(waiting, D.TAKEN)
            elif action == "none":
                answer(waiting, D.SKIPPED)
            elif action == "some":
                changes = {"view": "pick", "selected": "[]"}
            elif action == "tick":
                chosen = set(json.loads(prompt["selected"])) ^ {index}
                changes = {"selected": json.dumps(sorted(chosen))}
            elif action == "done":
                chosen = json.loads(prompt["selected"])
                answer([d for i, d in enumerate(doses) if i in chosen and d in waiting], D.TAKEN)
                changes = {"view": "one", "selected": "[]"}
            elif action in ("taken", "skipped", "not_sure"):
                answer([doses[index]], action)
            elif action == "later":
                for d in (waiting if index < 0 else [doses[index]]):
                    if d in waiting and d["status"] == D.WAITING and d.get("laters", 0) < MAX_LATERS:
                        self.store.update("Dose", d["id"], {"asks": 0, "laters": d.get("laters", 0) + 1,
                                                            "next_at": to_utc_text(self.care.now() + ASK_AGAIN_AFTER)})
            elif action == "change":
                changes = {"view": "change"}
            elif action == "fix":
                changes = {"view": "fix", "at_item": index}
            elif action.startswith("set-") and action[4:] in D.ANSWERS:
                answer([doses[index]], action[4:])
                changes = {"view": "one"}
            elif action == "back":
                changes = {"view": "one"}
            if changes:
                prompt = self._save(prompt, **changes)
        self.redraw(prompt)
        return ""

    def _tap_confirm(self, prompt: Dict, contact: Dict, action: str, index: int) -> str:
        items, chosen = json.loads(prompt["items"]), json.loads(prompt["selected"])
        if action == "wrong" and len(items) == 1:
            action, chosen = "done", [0]
        if action in ("wrong", "back", "tick"):
            changes = {"wrong": {"view": "pick"}, "back": {"view": "ask", "selected": "[]"},
                       "tick": {"selected": json.dumps(sorted(set(chosen) ^ {index}))}}[action]
            self.redraw(self._save(prompt, **changes))
            return ""
        if action == "done" and not chosen:
            return T.PICK_FIRST
        patient = self.store.patient(prompt["patient_id"])
        good, bad, bad_change = [], [], []
        with self.care.lock:
            now_listed = {m["name"]: m for m in self.store.medicines(patient["id"])}
            for i, item in enumerate(items):
                med = now_listed.get(item["name"])
                if not med or med.get("changed_at", "") != item["changed_at"]:
                    continue  # edited since this was shown: the new version is asked about separately
                ok = action == "right" or i not in chosen
                self.care.confirm_medicine(patient, item["name"], ok, contact["name"])
                (good if ok else bad_change if item["was"] else bad).append(item["label"])
        if bad + bad_change and self.notifier:
            self.notifier.disputed(patient, contact, bad + bad_change, prompt["id"])
        words = ([T.CONFIRMED.format(names=T.join(good))] if good else []) + ([T.DISPUTED.format(names=T.join(bad))] if bad else []) + (
            [T.DISPUTED_CHANGE.format(names=T.join(bad_change))] if bad_change else [])
        return self._finish(prompt, "\n\n".join(words) or "The list has changed since. " + T.ASKED_AGAIN)

    def _tap_which(self, prompt: Dict, contact: Dict, action: str, index: int) -> str:
        doses = self._doses(prompt)
        chosen = {"all": doses, "it": doses[index:index + 1], "none": []}.get(action, [])
        if not chosen:
            return self._finish(prompt, "All right, I haven't marked any.")
        for d in chosen:
            self.care.set_status(d["id"], prompt["status"], contact["name"], CHANNEL, prompt["message_id"])
        words = [f"{T.dose_button(d, self._today(prompt))} {T.WORD[prompt['status']]}" for d in chosen]
        return self._finish(prompt, T.saved(words), [[(T.B_THATS_WRONG, f"w:{prompt['message_id']}")]])

    def _tap_consent(self, prompt: Dict, contact: Dict, action: str, index: int) -> str:
        if action != "yes":
            return self._finish(prompt, T.CONSENT_NO)
        return self._finish(prompt, self.notifier.alert(prompt["patient_id"], contact["name"], "critical", json.loads(prompt["items"])[0], prompt["id"]))
