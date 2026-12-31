"""Starts and stops the bot inside the backend: one thread listens, one keeps time, two do slow work.

None of it runs on the server's main loop, so a slow chat request never delays a reminder.
Run ONE backend process: two would both fetch from Telegram and get in each other's way.
"""

import asyncio
import logging
import threading
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from backend.bot.channel import TelegramChannel, Unreachable
from backend.bot.conversation import Conversation
from backend.bot.notifier import Notifier
from backend.bot.prompts import Prompts
from backend.bot.reminders import Reminders
from backend.services.contacts import Contacts

logger = logging.getLogger(__name__)

TICK_SECONDS = 30


class Bot:
    def __init__(self, care, agent, channel, run, edits=lambda f, *a: f(*a), reading=lambda f, *a: f(*a)):
        """Without a channel (no token) only the clock works: it closes doses nobody could be asked about."""
        self.care, self.channel = care, channel
        self.contacts = Contacts(care)
        self.notifier = Notifier(care, self.contacts, channel) if channel else None
        self.prompts = Prompts(care, self.contacts, channel, self.notifier, edits)
        self.reminders = Reminders(care, self.contacts, self.prompts, self.notifier)
        self.conversation = Conversation(care, self.contacts, self.prompts, self.notifier, agent, channel, run, reading) if channel else None
        care.on_dose_change.append(self.prompts.dose_changed)
        if channel:
            agent.alert_family = self.notifier.alert
            self.notifier.recover()

    def tick(self) -> None:
        self.reminders.tick()
        if self.conversation:
            for patient in self.care.store.patients():
                self.conversation.retry(patient)


class Runner:
    def __init__(self, token: str, care, agent, loop: asyncio.AbstractEventLoop):
        self.stopping, self.caught_up = threading.Event(), threading.Event()
        self.pools = [ThreadPoolExecutor(1, "bot-edits"), ThreadPoolExecutor(1, "bot-reading")]
        channel = TelegramChannel(token) if token else None
        self.bot = Bot(care, agent, channel, lambda coro: asyncio.run_coroutine_threadsafe(coro, loop).result(120),
                       *(lambda f, *a, pool=p: pool.submit(f, *a) for p in self.pools))
        self.threads = [threading.Thread(target=self._keep_time, name="bot-clock", daemon=True)]
        if channel:
            self.threads.append(threading.Thread(target=self._listen, name="bot-listen", daemon=True))
        else:
            self.caught_up.set()

    def start(self) -> None:
        for t in self.threads:
            t.start()
        logger.info("Reminder bot: %s", "on" if self.bot.channel else "off (no TELEGRAM_BOT_TOKEN)")

    def stop(self) -> None:
        self.stopping.set()
        for pool in self.pools:
            pool.shutdown(wait=False, cancel_futures=True)

    def _listen(self) -> None:
        pause, wait = 2, 0  # the first fetch does not wait: answers given while the backend was off come first
        while not self.stopping.is_set():
            try:
                for number, incoming in self.bot.channel.poll(wait):
                    self.bot.conversation.handle(incoming)
                    self.bot.channel.done(number)
                pause, wait = 2, 25
                self.caught_up.set()
            except Unreachable as e:
                logger.warning("Telegram can't be reached, trying again in %s seconds: %s", pause, e)
                self.stopping.wait(pause)
                pause = min(pause * 2, 60)
            except Exception:
                logger.exception("Listening for bot messages failed")
                self.stopping.wait(10)

    def _keep_time(self) -> None:
        self.caught_up.wait(5)
        while not self.stopping.is_set():
            try:
                self.bot.tick()
            except Exception as e:
                logger.error("Reminders could not run just now: %s", type(e).__name__)
            self.stopping.wait(TICK_SECONDS)


_runner: Optional[Runner] = None


def start(loop: asyncio.AbstractEventLoop) -> None:
    global _runner
    from backend.agents.guardian_agent import get_guardian_agent
    from backend.config import get_settings
    from backend.services.care import get_care
    _runner = Runner(get_settings().telegram_bot_token, get_care(), get_guardian_agent(), loop)
    _runner.start()


def stop() -> None:
    if _runner:
        _runner.stop()


def channel() -> Optional[TelegramChannel]:
    return _runner.bot.channel if _runner else None
