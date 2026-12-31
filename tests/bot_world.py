"""An invented family with phones, a fake Telegram and a fake clock."""
import asyncio

from backend.agents.guardian_agent import GuardianAgent
from backend.bot.channel import Blocked, Incoming, Unreachable
from backend.bot.runner import Bot
from backend.services.care import CareService
from tests.fakes import Clock, MemoryStore
from tests.test_pipeline import FakeLLM


class FakeTelegram:
    """Remembers what each chat shows. `down` and `blocked` make sending fail."""
    def __init__(self):
        self.shown, self.order, self.taps, self.down, self.blocked, self.n = {}, [], [], False, set(), 0

    def _check(self, chat):
        if self.down:
            raise Unreachable("down")
        if chat in self.blocked:
            raise Blocked("blocked")

    def send(self, chat, text, buttons=None):
        self._check(chat)
        assert len(text) < 4096 and all(len(data.encode()) <= 64 for row in buttons or [] for _, data in row)
        self.n += 1
        self.shown[str(self.n)] = {"chat": chat, "text": text, "buttons": buttons or []}
        self.order.append(str(self.n))
        return str(self.n)

    def edit(self, chat, message, text, buttons=None):
        self._check(chat)
        assert all(len(data.encode()) <= 64 for row in buttons or [] for _, data in row)
        self.shown[message].update(text=text, buttons=buttons or [])

    def answer_tap(self, tap_id, words=""):
        self.taps.append(words)

    def username(self):
        return "test_bot"

    def link(self, code):
        return f"https://t.me/test_bot?start={code}"


class Phone:
    def __init__(self, world, chat):
        self.world, self.chat = world, chat

    @property
    def messages(self):
        return [{**self.world.telegram.shown[m], "id": m} for m in self.world.telegram.order if self.world.telegram.shown[m]["chat"] == self.chat]

    @property
    def texts(self):
        return [m["text"] for m in self.messages]

    @property
    def last(self):
        return self.messages[-1]["text"] if self.messages else ""

    def buttons(self, back=1):
        return [words for row in self.messages[-back]["buttons"] for words, _ in row]

    def tap(self, words, back=1):
        """Tap a button on the last message (or one further back). Returns what Telegram shows on the tap."""
        m = self.messages[-back]
        data = next(d for row in m["buttons"] for w, d in row if words in w)
        return self.tap_data(data, m["id"])

    def tap_data(self, data, message):
        self.world.n += 1
        self.world.bot.conversation.handle(Incoming(f"q{self.world.n}", self.chat, "tap", data=data, message=message))
        return self.world.telegram.taps[-1] if self.world.telegram.taps else ""

    def say(self, text, kind="text", id=None):
        self.world.n += 1
        self.world.bot.conversation.handle(Incoming(id or f"9-{self.world.n}", self.chat, kind, text=text))


class World:
    def __init__(self, store=None, clock=None, pid="P1", patient=None):
        self.store, self.clock, self.n = store or MemoryStore(), clock or Clock("2026-12-31T07:00:00+05:30"), 0
        if store is None:
            self.store.add_patient()
        self.pid, self.telegram, self.llm = pid, FakeTelegram(), FakeLLM()
        self.start()

    def start(self):
        """Also used to 'restart the backend': everything not in the store is forgotten."""
        self.care = CareService(self.store, self.clock)
        self.agent = GuardianAgent(care=self.care, llm=self.llm, side_effects=lambda m: [])
        self.bot = Bot(self.care, self.agent, self.telegram, asyncio.run)

    @property
    def patient(self):
        return self.store.patient(self.pid)

    def connect(self, name, chat, agree=True):
        code, _ = self.bot.contacts.invite(self.patient, name)
        phone = Phone(self, chat)
        phone.say(code, "start")
        if agree:
            phone.tap("I agree")
        return phone

    def tick(self, at=None, **forward):
        if at:
            self.clock.set(at if "T" in at else f"2026-12-31T{at}:00+05:30")
        if forward:
            self.clock.forward(**forward)
        self.bot.tick()

    def run_until(self, at, step=1):
        """Tick every minute up to a time, like the real clock."""
        stop = Clock(at if "T" in at else f"2026-12-31T{at}:00+05:30").at
        while self.clock.at < stop:
            self.clock.forward(minutes=step)
            self.bot.tick()

    def status(self, time="08:00", day="2026-12-31", med=None):
        found = [d["status"] for d in sorted(self.store.find("Dose", patient_id=self.pid, date=day, time=time), key=lambda d: d["medicine"])
                 if not med or d["medicine"] == med]
        return found[0] if len(found) == 1 else found


def ready(times=("08:00",), names=("Metformin", "Amlodipine"), **kw):
    """Robert is connected and has confirmed his medicines."""
    w = World(**kw)
    for n in names:
        w.store.has_medicine(name=n, times=list(times))
    robert = w.connect("Robert Johnson", "R")
    w.tick()
    if names:
        robert.tap("Yes, that's right")
    return w, robert
