"""The real threads, with a fake Telegram: reminders do not wait for a slow AI."""
import asyncio
import queue
import time

from backend.bot import runner
from backend.bot.channel import Incoming
from tests.bot_world import FakeTelegram, ready


async def test_a_slow_message_does_not_hold_up_a_reminder_or_a_tap(monkeypatch):
    w, robert = ready(names=["Metformin"])
    inbox, numbers = queue.Queue(), []

    class Line(FakeTelegram):
        def __init__(self, token):
            super().__init__()
            self.shown, self.order, self.n = w.telegram.shown, w.telegram.order, w.telegram.n

        def poll(self, wait):
            time.sleep(0.01)
            return [] if inbox.empty() else [inbox.get()]

        def done(self, number):
            numbers.append(number)

    started, release = asyncio.Event(), asyncio.Event()

    async def slow(text):
        started.set()
        await release.wait()
        return {"symptoms": [{"name": "cough"}], "medications": [], "events": []}
    w.llm.extract_entities = slow
    monkeypatch.setattr(runner, "TelegramChannel", Line)
    monkeypatch.setattr(runner, "TICK_SECONDS", 0.02)
    r = runner.Runner("1:x", w.care, w.agent, asyncio.get_running_loop())
    r.start()

    async def until(ok):
        for _ in range(200):
            if ok():
                return
            await asyncio.sleep(0.01)
        raise AssertionError("waited too long")
    try:
        inbox.put((1, Incoming("1-1", "R", "text", text="khansi ho rahi hai")))
        await asyncio.wait_for(started.wait(), 2)
        w.clock.set("2026-12-31T08:00:00+05:30")
        await until(lambda: "08:00 medicines" in robert.last)  # while the AI is still thinking
        m = robert.messages[-1]
        inbox.put((2, Incoming("q", "R", "tap", data=m["buttons"][0][0][1], message=m["id"])))
        await until(lambda: w.status() == "taken")
        release.set()
        await until(lambda: any("Saved: cough" in t for t in robert.texts))
        assert numbers == [1, 2]
    finally:
        r.stop()
