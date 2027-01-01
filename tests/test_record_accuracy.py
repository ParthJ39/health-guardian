"""A record must be right even when things go wrong: late messages, other days, and failures halfway through."""
import pytest

from backend.bot.channel import Incoming
from backend.core.clock import from_text
from backend.services.care import CareService
from tests.bot_world import ready
from tests.fakes import Clock, MemoryStore
from tests.test_care import world as real_world  # noqa: F401  (memory and real Neo4j)
from tests.test_pipeline import run, world  # noqa: F401

DEC31, JAN1 = "2026-12-31", "2027-01-01"


def took(name="Metformin", action="took", **more):
    return [{"name": name, "action": action, **more}]


# ---------- a message read late is about the time it was written ----------

async def test_a_message_read_the_next_day_marks_the_day_it_was_written(world):  # noqa: F811
    agent, store, llm, clock = world
    llm.fail = True
    await run(agent, "took lisinopril")
    clock.set(f"{JAN1}T09:10:00+05:30")
    llm.fail, llm.entities["medications"] = False, took("Lisinopril")
    await agent.read(store.find("Message")[0], retry=True)
    dose = store.get("Dose", f"P1|Lisinopril|{DEC31}|08:00")
    assert dose["status"] == "taken" and from_text(dose["answered_at"]) == from_text(f"{DEC31}T08:10:00+05:30")
    assert store.get("Dose", f"P1|Lisinopril|{JAN1}|08:00")["status"] == "waiting"
    assert store.entries("P1", type="medication_taken")[0]["timestamp"].startswith(f"{DEC31}T08:10")


async def test_a_late_message_never_replaces_a_newer_answer_or_moves_to_another_dose(world):  # noqa: F811
    agent, store, llm, clock = world
    clock.set(f"{DEC31}T20:10:00+05:30")
    agent.care.sync_doses(store.patient("P1"))
    agent.care.set_status(f"P1|Lisinopril|{DEC31}|08:00", "taken", "Linda")
    store.set_medicine("P1", "Lisinopril", {"time_schedule": ["08:00", "20:00"]})
    agent.care.sync_doses(store.patient("P1"))
    llm.fail = True
    await run(agent, "took lisinopril")
    clock.forward(minutes=5)
    agent.care.set_status(f"P1|Lisinopril|{DEC31}|20:00", "skipped", "Kevin")
    llm.fail, llm.entities["medications"] = False, took("Lisinopril")
    await agent.read(store.find("Message")[0], retry=True)
    evening = store.get("Dose", f"P1|Lisinopril|{DEC31}|20:00")
    assert (evening["status"], evening["by"]) == ("skipped", "Kevin")


async def test_a_late_message_about_a_dose_already_marked_leaves_the_other_dose_alone(world):  # noqa: F811
    agent, store, llm, clock = world
    clock.set(f"{DEC31}T19:40:00+05:30")
    llm.fail = True
    await run(agent, "took metformin")
    clock.forward(minutes=5)
    agent.care.sync_doses(store.patient("P1"))
    agent.care.set_status(f"P1|Metformin|{DEC31}|20:00", "taken", "Kevin")
    llm.fail, llm.entities["medications"] = False, took()
    out = await agent.read(store.find("Message")[0], retry=True)
    assert store.get("Dose", f"P1|Metformin|{DEC31}|08:00")["status"] == "waiting"
    assert out["unclear"][0]["times"] == ["08:00"]


def test_a_telegram_message_sent_while_the_backend_was_off_keeps_its_own_time():
    w, robert = ready(names=["Metformin"])
    w.llm.entities["medications"] = took()
    w.clock.set(f"{JAN1}T07:30:00+05:30")
    w.bot.conversation.handle(Incoming("9-500", "R", "text", text="took metformin", sent=from_text(f"{DEC31}T08:10:00+05:30")))
    assert w.status(day=DEC31) == "taken" and w.status(day=JAN1) == "waiting"


def test_a_phone_clock_ahead_of_ours_is_not_the_future():
    care = CareService(MemoryStore(), Clock())
    care.store.add_patient()
    message = care.keep_message("P1", "hello", "Linda", "telegram", "1", at=from_text("2027-05-01T08:00:00+05:30"))
    assert from_text(message["at"]) == care.now()


# ---------- another day ----------

async def test_yesterday_marks_yesterday_never_today(world):  # noqa: F811
    agent, store, llm, clock = world
    agent.care.sync_doses(store.patient("P1"))
    clock.set(f"{JAN1}T08:30:00+05:30")
    llm.entities["medications"] = took("Lisinopril", when="yesterday")
    out = await run(agent, "Papa took lisinopril yesterday")
    assert store.get("Dose", f"P1|Lisinopril|{DEC31}|08:00")["status"] == "taken"
    assert store.get("Dose", f"P1|Lisinopril|{JAN1}|08:00")["status"] == "waiting"
    assert out["metadata"]["logged"] == ["medication event: Lisinopril 08:00 yesterday"]


async def test_yesterday_with_two_open_doses_asks(world):  # noqa: F811
    agent, store, llm, clock = world
    agent.care.sync_doses(store.patient("P1"))
    clock.set(f"{JAN1}T08:30:00+05:30")
    llm.entities["medications"] = took(when="yesterday")
    out = await run(agent, "took metformin yesterday")
    assert {d["status"] for d in store.find("Dose")} == {"waiting"}
    assert out["metadata"]["unclear"][0]["times"] == ["08:00", "20:00"] and "yesterday" in out["notice"]["text"]


@pytest.mark.parametrize("when", ["yesterday", "other"])
async def test_another_day_with_no_matching_dose_marks_nothing(world, when):  # noqa: F811
    agent, store, llm, clock = world
    llm.entities["medications"] = took("Lisinopril", when=when)
    await run(agent, "took lisinopril")
    assert {d["status"] for d in agent.care.sync_doses(store.patient("P1"))} == {"waiting"}
    assert [e["type"] for e in store.entries("P1")] == ["medication_mentioned"]


async def test_an_as_needed_medicine_taken_yesterday_is_not_logged_as_today(world):  # noqa: F811
    agent, store, llm, clock = world
    store.has_medicine("P1", "Dolo", [], repeat="as_needed")
    llm.entities["medications"] = took("Dolo", when="yesterday")
    await run(agent, "took dolo yesterday")
    entry, = store.entries("P1")
    assert entry["type"] == "medication_mentioned" and "yesterday" in entry["description"]


# ---------- someone else's medicine ----------

@pytest.mark.parametrize("gender,by,person,marked", [
    ("Male", "Linda", "she", False), ("Female", "Linda", "she", True), ("Male", "Linda", "he", True), ("Other", "Linda", "she", True),
    ("Male", "Linda", "sender", False), ("Male", "Robert Johnson", "sender", True), ("Male", "", "sender", True),
    ("Male", "Robert Johnson", "he", True), ("Male", "Linda", "not_said", True),
])
async def test_a_dose_someone_else_took_is_never_marked(world, gender, by, person, marked):  # noqa: F811
    agent, store, llm, clock = world
    store.update_patient("P1", {"gender": gender})
    llm.entities["medications"] = took("Lisinopril", person=person)
    out = await run(agent, "mummy took her lisinopril", by=by)
    assert (store.get("Dose", f"P1|Lisinopril|{DEC31}|08:00") or {}).get("status", "waiting") == ("taken" if marked else "waiting")
    assert marked or "someone else" in out["notice"]["text"]


def test_the_bot_says_when_it_took_a_message_to_be_about_someone_else():
    w, robert = ready(names=["Metformin"])
    w.store.update_patient("P1", {"gender": "Male"})
    w.tick("08:00")
    w.llm.entities["medications"] = took(person="she")
    robert.say("mummy took her metformin")
    assert w.status() == "waiting" and "someone else" in robert.last


# ---------- failures halfway ----------

def test_a_dose_and_its_feed_line_are_saved_together_or_not_at_all(real_world, monkeypatch):  # noqa: F811
    care, store, patient, med, clock = real_world
    dose = care.sync_doses(patient)[0]
    good = store.entry_step
    monkeypatch.setattr(store, "entry_step", lambda *a: 1 / 0)
    with pytest.raises(Exception):
        care.set_status(dose["id"], "taken", "Linda")
    assert store.get("Dose", dose["id"])["status"] == "waiting" and store.entries(patient["id"]) == []
    monkeypatch.setattr(store, "entry_step", good)
    care.set_status(dose["id"], "taken", "Linda")
    assert store.get("Dose", dose["id"])["status"] == "taken"
    assert [e["type"] for e in store.entries(patient["id"])] == ["medication_taken"]


def test_a_missing_feed_line_is_repaired_by_the_next_tap(real_world):  # noqa: F811
    care, store, patient, med, clock = real_world
    dose = care.sync_doses(patient)[0]
    care.set_status(dose["id"], "taken", "Linda")
    store.remove_entry(patient["id"], f"dose:{dose['id']}")  # as older versions could leave it
    clock.forward(minutes=10)
    care.set_status(dose["id"], "taken", "Kevin")
    entry, = store.entries(patient["id"])
    assert entry["type"] == "medication_taken" and entry["logged_by"] == "Linda" and "T08:05" in entry["timestamp"]


def test_a_message_that_failed_halfway_is_not_saved_twice_and_does_not_repeat_forever(monkeypatch):
    w, robert = ready()
    w.llm.entities.update(symptoms=[{"name": "cough"}], events=[{"type": "note", "description": "slept badly"}])
    good = w.care.log_event
    calls = []

    def broken(*a, **k):
        calls.append(1)
        raise ConnectionError("down")
    monkeypatch.setattr(w.care, "log_event", broken)
    robert.say("coughing, slept badly")
    w.run_until("07:04")
    assert len(calls) == 4  # two tries, each stopped twice: at the note, and at the 'not read' line
    monkeypatch.setattr(w.care, "log_event", good)
    w.run_until("07:30")
    assert sorted(e["kind"] for e in w.store.entries("P1")) == ["Event", "Symptom"]


def test_a_message_that_can_never_be_saved_ends_with_a_clear_answer(monkeypatch):
    w, robert = ready(names=[])
    w.llm.entities["events"] = [{"type": "note", "description": "x"}]
    monkeypatch.setattr(w.care, "log_event", lambda *a, **k: 1 / 0)
    robert.say("slept badly today")
    n = len(robert.messages)
    w.run_until("12:00", step=2)
    assert len(robert.messages) == n + 1 and "could not" in robert.last.lower()
