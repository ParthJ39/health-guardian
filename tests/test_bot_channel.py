"""The Telegram part, with a fake web server. No request leaves the machine."""
import json
import logging

import httpx
import pytest

from backend.bot.channel import Blocked, TelegramChannel, Unreachable

TOKEN = "123:SECRET"


def channel(answer):
    calls = []

    def respond(request):
        calls.append((request.url.path.rsplit("/", 1)[1], json.loads(request.content)))
        return answer(calls[-1][0]) if callable(answer) else httpx.Response(200, json=answer)
    return TelegramChannel(TOKEN, httpx.Client(transport=httpx.MockTransport(respond))), calls


def test_send_with_buttons():
    ch, calls = channel({"ok": True, "result": {"message_id": 7}})
    assert ch.send("5", "Hello", [[("Taken", "p:1:taken")]]) == "7"
    assert calls[0] == ("sendMessage", {"chat_id": "5", "text": "Hello", "reply_markup": {"inline_keyboard": [[{"text": "Taken", "callback_data": "p:1:taken"}]]}})


@pytest.mark.parametrize("body,error", [
    ({"ok": False, "error_code": 403, "description": "Forbidden: bot was blocked by the user"}, Blocked),
    ({"ok": False, "error_code": 400, "description": "Bad Request: chat not found"}, Blocked),
    ({"ok": False, "error_code": 429, "description": "Too Many Requests: retry after 5"}, Unreachable),
    ({"ok": False, "error_code": 401, "description": "Unauthorized"}, Unreachable),
])
def test_failures(body, error):
    ch, _ = channel(body)
    with pytest.raises(error):
        ch.send("5", "Hello")


def test_an_unchanged_edit_is_fine():
    ch, _ = channel({"ok": False, "error_code": 400, "description": "Bad Request: message is not modified"})
    ch.edit("5", "7", "Hello")


def test_the_token_never_reaches_a_log_or_an_error(caplog):
    def broken(_):
        raise httpx.ConnectError(f"cannot reach https://api.telegram.org/bot{TOKEN}/sendMessage")
    ch, _ = channel(broken)
    with caplog.at_level(logging.INFO), pytest.raises(Unreachable) as e:
        ch.send("5", "Hello")
    ok, _ = channel({"ok": True, "result": {"message_id": 1}})
    ok.send("5", "Hello")
    chain, texts = e.value, []
    while chain:
        texts.append(str(chain))
        chain = None if chain.__suppress_context__ else chain.__context__
    assert "SECRET" not in caplog.text + "".join(texts)


def test_reading_updates_and_moving_on():
    updates = [
        {"update_id": 10, "message": {"message_id": 1, "chat": {"id": 5, "type": "private"}, "text": "/start abc"}},
        {"update_id": 11, "message": {"message_id": 2, "chat": {"id": 5, "type": "private"}, "voice": {}}},
        {"update_id": 12, "message": {"message_id": 3, "chat": {"id": -9, "type": "group"}, "text": "hello"}},
        {"update_id": 13, "callback_query": {"id": "q1", "data": "p:1:taken", "message": {"message_id": 4, "chat": {"id": 5}}}},
        {"update_id": 15, "message": {"message_id": 5, "date": 1798684800, "chat": {"id": 5, "type": "private"}, "text": "late"}},
        {"update_id": 14, "my_chat_member": {"chat": {"id": 5}, "new_chat_member": {"status": "kicked"}}},
    ]
    ch, calls = channel({"ok": True, "result": updates})
    got = ch.poll(0)
    assert [(i.kind, i.text or i.data) for _, i in got] == [("start", "abc"), ("voice", ""), ("tap", "p:1:taken"), ("text", "late"), ("blocked", "")]
    for number, _ in got:
        ch.done(number)
    ch.poll(0)
    assert calls[1][1]["offset"] == 16 and got[3][1].sent.isoformat() == "2026-12-31T02:40:00+00:00" and got[0][1].id == "123-10"
