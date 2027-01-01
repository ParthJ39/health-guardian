"""What the bot does with each thing a person sends. Every reply is a fixed sentence from texts.py."""

import logging
from datetime import timedelta
from typing import Callable, Dict, List, Optional

from backend.bot import texts as T
from backend.bot.channel import Blocked, Incoming, Unreachable
from backend.config import get_settings
from backend.core.clock import from_text
from backend.core.danger import check_text, urgent_reply, worst

logger = logging.getLogger(__name__)

RETRY_AFTER = [timedelta(minutes=m) for m in (2, 5, 15, 30)]  # then the sender is told it could not be read


class Conversation:
    def __init__(self, care, contacts, prompts, notifier, agent, channel, run: Callable, later: Callable = lambda f, *a: f(*a)):
        """`run` runs async code and waits. `later` queues work, so a slow AI never holds up a button."""
        self.care, self.store, self.contacts, self.prompts, self.notifier = care, care.store, contacts, prompts, notifier
        self.agent, self.channel, self.run, self.later = agent, channel, run, later
        self._reading = set()
        self._strangers = set()

    def handle(self, incoming: Incoming) -> None:
        """Never raises: one bad message must not stop the bot."""
        try:
            {"tap": self._tap, "start": self._start, "text": self._text, "blocked": self._gone}.get(incoming.kind, self._cannot_read)(incoming)
        except Blocked:
            pass
        except Exception:
            logger.exception("Could not handle a %s from the bot", incoming.kind)
            if incoming.kind == "tap":
                self.channel.answer_tap(incoming.id, T.NOT_SAVED)
            else:
                self._say(incoming.chat, T.NOT_SAVED)

    def _say(self, chat: str, text: str, buttons: Optional[List] = None) -> None:
        try:
            self.channel.send(chat, text, buttons)
        except (Unreachable, Blocked) as e:
            logger.warning("A reply did not go out: %s", e)

    @property
    def _numbers(self) -> str:
        return get_settings().emergency_numbers

    # ---------- connecting ----------

    def _start(self, incoming: Incoming) -> None:
        if not incoming.text:
            contact = self.contacts.by_chat(incoming.chat)
            return self._command(contact, "/help") if contact and contact["state"] == "active" else self._stranger(incoming.chat, contact)
        result, contact = self.contacts.open_link(incoming.text, incoming.chat)
        if result != "ok":
            return self._say(incoming.chat, T.BAD_LINK if result == "bad" else T.ALREADY_CONNECTED)
        patient = self.store.patient(contact["patient_id"])
        family = [n for n in patient.get("care_circle") or [] if n != contact["name"]]
        self._say(incoming.chat, T.welcome(contact, patient, self.contacts.gets_reminders(contact), family),
                  [[(T.B_AGREE, "c:agree"), (T.B_DISAGREE, "c:no")]])

    def _stranger(self, chat: str, contact: Optional[Dict]) -> None:
        if contact:
            self._say(chat, T.PLEASE_AGREE)
        elif chat not in self._strangers:
            self._strangers.add(chat)
            self._say(chat, T.STRANGER.format(numbers=self._numbers))

    def _agree(self, contact: Dict) -> None:
        contact = self.contacts.agree(contact)
        patient = self.store.patient(contact["patient_id"])
        if self.contacts.gets_reminders(contact):
            listed = [m for m in self.store.medicines(patient["id"]) if m.get("active") is not False]
            self._say(contact["chat"], T.CONNECTED_REMINDERS if listed else T.CONNECTED_NO_MEDICINES)
        else:
            self._say(contact["chat"], T.CONNECTED_FAMILY)
        if not contact.get("is_patient"):
            self._command(contact, "/settings")

    def _gone(self, incoming: Incoming) -> None:
        contact = self.contacts.by_chat(incoming.chat)
        if contact:
            self.contacts.disconnect(contact, "blocked")

    # ---------- taps ----------

    def _tap(self, incoming: Incoming) -> None:
        """Buttons: c: connect, p: prompt, w: that's wrong, s: my settings, f: family member on or off, say."""
        kind, _, rest = incoming.data.partition(":")
        contact = self.contacts.by_chat(incoming.chat)
        words = ""
        if not contact:
            words = T.OLD_BUTTON
        elif kind == "c":
            if contact["state"] != "pending":
                words = T.OLD_BUTTON
            else:
                self._edit(incoming, "✓" if rest == "agree" else T.DECLINED)
                self._agree(contact) if rest == "agree" else self.contacts.disconnect(contact)
        elif contact["state"] != "active":
            words = T.PLEASE_AGREE
        elif kind == "p":
            prompt_id, action, *index = rest.split(":")
            words = self.prompts.tap(contact, prompt_id, action, int(index[0]) if index else -1)
        elif kind == "w":
            words = self._wrong(contact, rest, incoming)
        elif kind == "say":
            self._say(contact["chat"], T.BOTHERING)
        elif kind == "s" and rest in T.SETTINGS and not contact.get("is_patient"):
            self.store.update("Contact", contact["id"], {"updates": rest})
            self._edit(incoming, *self._settings(self.contacts.get(contact["id"])))
        elif kind == "f" and contact.get("is_patient"):
            other = self.contacts.by_key(self.store.patient(contact["patient_id"]), rest)
            if other and not other.get("is_patient"):
                self.store.update("Contact", other["id"], {"off": not other.get("off")})
            self._edit(incoming, *self._family(contact))
        else:
            words = T.OLD_BUTTON
        self.channel.answer_tap(incoming.id, words)

    def _edit(self, incoming: Incoming, text: str, buttons: Optional[List] = None) -> None:
        try:
            self.channel.edit(incoming.chat, incoming.message, text, buttons)
        except (Unreachable, Blocked) as e:
            logger.warning("Could not update a message: %s", e)

    def _wrong(self, contact: Dict, message_id: str, incoming: Incoming) -> str:
        message = self.store.get("Message", message_id)
        if not message or message["patient_id"] != contact["patient_id"] or message["by"] != contact["name"]:
            return T.OLD_BUTTON
        if not self.care.undo_message(message_id, contact["name"]):
            return T.ALREADY_UNDONE
        self._edit(incoming, T.UNDONE)
        self.notifier.withdraw(contact["patient_id"], message_id, contact["name"])
        return ""

    # ---------- commands ----------

    def _command(self, contact: Dict, command: str) -> None:
        chat, is_patient = contact["chat"], bool(contact.get("is_patient"))
        if command == "/stop":
            self.contacts.disconnect(contact)
            self._say(chat, T.STOPPED)
        elif command == "/family" and is_patient:
            self._say(chat, *self._family(contact))
        elif command == "/settings" and not is_patient:
            self._say(chat, *self._settings(contact))
        else:
            self._say(chat, T.help_text(self.contacts.gets_reminders(contact), is_patient))

    def _settings(self, contact: Dict):
        now = contact.get("updates") or "summary"
        text = T.settings_question(self.store.patient(contact["patient_id"]), now)
        return text, [[(f"{'✓ ' if k == now else ''}{words}", f"s:{k}")] for k, words in T.SETTINGS.items()]

    def _family(self, contact: Dict):
        others = [c for c in self.contacts.all(self.store.patient(contact["patient_id"])) if c["state"] == "active" and not c.get("is_patient")]
        return T.family_list(others), [[(f"Turn {'on' if c.get('off') else 'off'}: {c['name']}", f"f:{c['key']}")] for c in others]

    # ---------- messages ----------

    def _cannot_read(self, incoming: Incoming) -> None:
        contact = self.contacts.by_chat(incoming.chat)
        if not contact or contact["state"] != "active":
            return self._stranger(incoming.chat, contact)
        self._say(incoming.chat, T.VOICE.format(numbers=self._numbers) if incoming.kind == "voice" else T.ONLY_TEXT)

    def _text(self, incoming: Incoming) -> None:
        text, chat = incoming.text, incoming.chat
        danger = worst(check_text(text))
        if danger:
            self._say(chat, urgent_reply(danger, self._numbers))  # before the database and the AI: both may be down
        contact = self.contacts.by_chat(chat)
        if not contact or contact["state"] != "active":
            return None if danger else self._stranger(chat, contact)
        if text.startswith("/"):
            return self._command(contact, text.split()[0].split("@")[0].lower())
        if danger and danger.category == "suicide":
            return self._ask_consent(contact, danger.concern)
        message = self.care.keep_message(contact["patient_id"], text, contact["name"], "telegram", incoming.id, incoming.sent)
        if message:
            self._reading.add(message["id"])
            self.later(self._read, contact, message)

    def _ask_consent(self, contact: Dict, concern: str) -> None:
        """Nothing is saved or shared. The family hears only after a yes; silence is not a yes."""
        patient = self.store.patient(contact["patient_id"])
        if [c for c in self.contacts.family(patient) if c["id"] != contact["id"]]:
            self.prompts.send(patient, contact, "consent", [concern])
        else:
            self._say(contact["chat"], f"{T.PRIVATE} {T.CONSENT_NOBODY}")

    def _read(self, contact: Dict, message: Dict, retry: bool = False) -> None:
        try:
            out = self.run(self.agent.read(message))
            if retry and out["status"] in ("unread", "not_saved"):
                return self._still_unread(contact, message)
            self._reply(contact, out, T.RETRIED.format(text=message["text"][:200]) if retry else "")
        except Exception:
            logger.exception("Could not reply to a message")
            self._say(contact["chat"], T.NOT_SAVED)
        finally:
            self._reading.discard(message["id"])

    def _reply(self, contact: Dict, out: Dict, opening: str = "") -> None:
        chat, mid, danger = contact["chat"], (out["message"] or {}).get("id", ""), out["danger"]
        if out["status"] == "private":
            self._say(chat, urgent_reply(danger, self._numbers))
            return self._ask_consent(contact, danger.concern)
        if out["level"] in ("high", "critical") and out["concern"]:  # found by reading, not by the danger words
            advice = f"This sounds urgent: {out['concern']}. Call {self._numbers} now." if out["level"] == "critical" else (
                f"This needs attention: {out['concern']}. Please contact your doctor today. If it gets worse, call {self._numbers}.")
            self._say(chat, advice)
        if out["told"]:
            self._say(chat, out["told"])
        if out["status"] in ("not_saved", "unread"):
            return self._say(chat, T.NOT_SAVED if out["status"] == "not_saved" else T.UNREAD)
        lines = [T.saved(out["saved"])] if out["saved"] else []
        if out["unknown"]:
            lines.append(T.unknown(out["unknown"]))
        if out["others"]:
            lines.append(T.SOMEONE_ELSE)
        if out["questions"]:
            lines.append(T.QUESTION)
        if lines or not out["unclear"]:
            self._say(chat, opening + ("\n".join(lines) or T.NOTE), [[(T.B_THATS_WRONG, f"w:{mid}")]] if lines else None)
        patient = self.store.patient(contact["patient_id"])
        for item in out["unclear"]:
            self.prompts.send(patient, contact, "which", item["dose_ids"], status=item["status"], message_id=mid)

    # ---------- messages the AI could not read the first time ----------

    def retry(self, patient: Dict) -> None:
        """Called by the clock. Also picks up messages kept just before the backend stopped."""
        now = self.care.now()
        for state in ("unread", "saved"):
            for m in self.store.find("Message", patient_id=patient["id"], channel="telegram", state=state):
                tries = m.get("attempts", 0)
                since = now - from_text(m.get("tried_at") or m["at"])
                if m["id"] in self._reading or since < RETRY_AFTER[min(max(tries, 1), len(RETRY_AFTER)) - 1]:
                    continue
                contact = next((c for c in self.contacts.all(patient) if c["name"] == m["by"] and c["state"] == "active"), None)
                if not contact:
                    continue
                self._reading.add(m["id"])
                self.later(self._read, contact, m, True)

    def _still_unread(self, contact: Dict, message: Dict) -> None:
        if message.get("attempts", 0) + 1 > len(RETRY_AFTER):
            self.store.update("Message", message["id"], {"state": "unreadable"})
            self._say(contact["chat"], T.UNREADABLE.format(text=message["text"][:200]))
