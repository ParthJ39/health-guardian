"""Telegram: fetch messages and taps, send messages and buttons. Knows nothing about health.

Another app (WhatsApp) would be another class with the same methods.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)
# httpx logs every address it calls, and Telegram addresses contain the secret token.
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)

Buttons = List[List[Tuple[str, str]]]  # rows of (words, data); data is at most 64 bytes


class Unreachable(Exception):
    """The message did not go through; trying again later may work."""


class Blocked(Exception):
    """This person has blocked the bot or deleted the chat."""


@dataclass
class Incoming:
    id: str
    chat: str
    kind: str  # text | tap | start | voice | other | blocked
    text: str = ""
    data: str = ""
    message: str = ""  # the message a tapped button belongs to
    sent: Optional[datetime] = None  # when it was written; it can reach us hours later


class TelegramChannel:
    def __init__(self, token: str, client: Optional[httpx.Client] = None):
        self._base = f"https://api.telegram.org/bot{token}/"
        self._client = client or httpx.Client()
        self._bot = token.split(":")[0]  # the public number of the bot, so another bot's messages never look like repeats
        self._offset = 0
        self._username = ""

    def _call(self, method: str, timeout: float = 10, **params):
        try:
            r = self._client.post(self._base + method, json=params, timeout=timeout)
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise Unreachable(f"{method}: {type(e).__name__}") from None  # never the address: it holds the token
        if body.get("ok"):
            return body["result"]
        code, words = body.get("error_code"), body.get("description", "")
        if code == 403 or "chat not found" in words:
            raise Blocked(words)
        if "message is not modified" in words:
            return None
        raise Unreachable(f"{method}: {code} {words}")

    def username(self) -> str:
        if not self._username:
            self._username = self._call("getMe")["username"]
        return self._username

    def link(self, code: str) -> str:
        return f"https://t.me/{self.username()}?start={code}"

    def send(self, chat: str, text: str, buttons: Optional[Buttons] = None) -> str:
        return str(self._call("sendMessage", chat_id=chat, text=text, **self._keyboard(buttons))["message_id"])

    def edit(self, chat: str, message: str, text: str, buttons: Optional[Buttons] = None) -> None:
        self._call("editMessageText", chat_id=chat, message_id=int(message), text=text,
                   **(self._keyboard(buttons) or {"reply_markup": {"inline_keyboard": []}}))

    def answer_tap(self, tap_id: str, words: str = "") -> None:
        """Stops the button's spinner. Not worth failing over."""
        try:
            self._call("answerCallbackQuery", callback_query_id=tap_id, text=words)
        except (Unreachable, Blocked):
            pass

    @staticmethod
    def _keyboard(buttons: Optional[Buttons]) -> dict:
        if not buttons:
            return {}
        return {"reply_markup": {"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in row] for row in buttons]}}

    def poll(self, wait: int = 25) -> List[Tuple[int, Incoming]]:
        """New messages and taps. Call `done(number)` after handling each, so a crash does not lose it."""
        updates = self._get_updates(wait)
        out = []
        for u in updates:
            incoming = self._read(u)
            if incoming:
                out.append((u["update_id"], incoming))
            else:
                self.done(u["update_id"])
        return out

    def _get_updates(self, wait: int):
        try:
            r = self._client.post(self._base + "getUpdates", timeout=wait + 10, json={
                "offset": self._offset, "timeout": wait, "allowed_updates": ["message", "callback_query", "my_chat_member"]})
            body = r.json()
        except (httpx.HTTPError, ValueError) as e:
            raise Unreachable(f"getUpdates: {type(e).__name__}") from None
        if not body.get("ok"):
            raise Unreachable(f"getUpdates: {body.get('error_code')} {body.get('description', '')}")
        return body["result"]

    def done(self, number: int) -> None:
        self._offset = max(self._offset, number + 1)

    def _read(self, u: dict) -> Optional[Incoming]:
        uid = f"{self._bot}-{u['update_id']}"
        if "callback_query" in u:
            q = u["callback_query"]
            message = q.get("message") or {}
            return Incoming(q["id"], str((message.get("chat") or {}).get("id", "")), "tap", data=q.get("data", ""), message=str(message.get("message_id", "")))
        if "my_chat_member" in u:
            m = u["my_chat_member"]
            gone = m["new_chat_member"]["status"] in ("kicked", "left")
            return Incoming(uid, str(m["chat"]["id"]), "blocked") if gone else None
        m = u.get("message")
        if not m or m["chat"].get("type") != "private":
            return None  # groups are ignored: health messages belong in a private chat
        chat, text = str(m["chat"]["id"]), m.get("text", "")
        sent = datetime.fromtimestamp(m["date"], timezone.utc) if m.get("date") else None
        if text.startswith("/start"):
            return Incoming(uid, chat, "start", text=text[6:].strip())
        if text:
            return Incoming(uid, chat, "text", text=text, sent=sent)
        return Incoming(uid, chat, "voice" if ("voice" in m or "audio" in m or "video_note" in m) else "other", text=m.get("caption", ""))
