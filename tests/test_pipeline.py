"""One message, start to finish, with a stand-in for the AI."""
import json

import pytest

from backend.agents.guardian_agent import GuardianAgent
from backend.services.care import CareService
from tests.fakes import Clock, MemoryStore


class FakeLLM:
    def __init__(self, **entities):
        self.entities = {"symptoms": [], "medications": [], "events": [], **entities}
        self.fail = False
        self.replies = 0

    async def extract_entities(self, text):
        if self.fail:
            raise RuntimeError("invalid key")
        return json.loads(json.dumps(self.entities))

    async def generate_response_stream(self, **kw):
        self.replies += 1
        yield "Noted."


class BrokenStore(MemoryStore):
    """Neo4j has stopped."""
    def create(self, *a):
        raise ConnectionError("down")
    patient = medicines = find = create


@pytest.fixture
def world():
    store, clock = MemoryStore(), Clock("2026-12-31T08:10:00+05:30")
    store.add_patient()
    store.has_medicine("P1", "Metformin", ["08:00", "20:00"])
    store.has_medicine("P1", "Lisinopril", ["08:00"])
    llm = FakeLLM()
    return GuardianAgent(care=CareService(store, clock), llm=llm, side_effects=lambda m: ["Dizziness"] if m == "Lisinopril" else []), store, llm, clock


async def run(agent, text, by="Linda"):
    out = {"content": ""}
    async for c in agent.process_message_stream(text, "P1", [], by):
        if c["type"] == "content":
            out["content"] += c["data"]
        else:
            out[c["type"]] = c["data"]
    return out


async def test_symptom_is_saved_with_the_original_words(world):
    agent, store, llm, _ = world
    llm.entities["symptoms"] = [{"name": "dizziness", "severity": "moderate", "context": "after eating"}]
    out = await run(agent, "thoda chakkar aa raha hai")
    entry, = store.entries("P1")
    assert entry["name"] == "dizziness" and entry["description"] == "thoda chakkar aa raha hai" and entry["logged_by"] == "Linda"
    assert store.get("Message", entry["message_id"])["state"] == "read"
    assert out["metadata"]["context"]["potential_side_effects"][0]["medication"] == "Lisinopril"


async def test_ai_failure_keeps_the_message_and_says_so(world):
    agent, store, llm, _ = world
    llm.fail = True
    out = await run(agent, "Papa felt dizzy")
    assert out["metadata"]["status"] == "unread" and out["metadata"]["logged"] == []
    assert "couldn't read it" in out["content"] and llm.replies == 0
    assert store.find("Message")[0]["text"] == "Papa felt dizzy" and store.find("Message")[0]["state"] == "unread"
    assert store.entries("P1")[0]["type"] == "unread_message"


async def test_ai_failure_still_gives_the_emergency_reply(world):
    agent, store, llm, _ = world
    llm.fail = True
    out = await run(agent, "he has chest pain")
    assert out["urgent"]["level"] == "critical" and "112" in out["urgent"]["text"]


async def test_database_down_still_gives_the_emergency_reply_and_never_says_saved():
    agent = GuardianAgent(care=CareService(BrokenStore(), Clock()), llm=FakeLLM(), side_effects=lambda m: [])
    out = await run(agent, "chest pain")
    assert "112" in out["urgent"]["text"]
    assert out["metadata"]["status"] == "not_saved" and "not saved" in out["content"].lower()
    out = await run(agent, "Papa slept well")
    assert "urgent" not in out and "not saved" in out["content"].lower() and out["metadata"]["logged"] == []


async def test_took_closes_the_one_matching_dose(world):
    agent, store, llm, _ = world
    llm.entities["medications"] = [{"name": "metformin", "action": "took"}]
    out = await run(agent, "took metformin")
    assert store.get("Dose", "P1|Metformin|2026-12-31|08:00")["status"] == "taken"
    assert store.get("Dose", "P1|Metformin|2026-12-31|20:00")["status"] == "waiting"
    assert out["metadata"]["logged"] == ["medication event: Metformin 08:00"]


async def test_taking_does_not_close_a_dose(world):
    agent, store, llm, _ = world
    llm.entities["medications"] = [{"name": "Metformin", "action": "taking"}]
    await run(agent, "he is taking metformin")
    assert {d["status"] for d in store.find("Dose")} <= {"waiting"}


async def test_two_possible_doses_are_never_guessed(world):
    agent, store, llm, clock = world
    clock.set("2026-12-31T19:30:00+05:30")
    llm.entities["medications"] = [{"name": "Metformin", "action": "took"}]
    out = await run(agent, "took metformin")
    assert {d["status"] for d in store.find("Dose")} == {"waiting"}
    assert out["metadata"]["unclear"][0]["times"] == ["08:00", "20:00"]
    assert "Today screen" in out["notice"]["text"]


async def test_missed_is_saved_as_skipped(world):
    agent, store, llm, _ = world
    llm.entities["medications"] = [{"name": "Lisinopril", "action": "missed"}]
    await run(agent, "missed lisinopril")
    assert store.get("Dose", "P1|Lisinopril|2026-12-31|08:00")["status"] == "skipped"


async def test_unknown_medicine_is_kept_as_a_note_never_added(world):
    agent, store, llm, _ = world
    llm.entities["medications"] = [{"name": "Crocin", "action": "took"}]
    out = await run(agent, "took crocin")
    assert store.entries("P1")[0]["type"] == "note" and out["metadata"]["unknown"] == ["Crocin"]
    assert len(store.medicines("P1")) == 2


async def test_readings_visits_and_incidents_are_saved(world):
    agent, store, llm, _ = world
    llm.entities["events"] = [{"type": "measurement", "description": "Blood pressure 140/90"},
                              {"type": "safety_incident", "description": "Left the gas on"}]
    out = await run(agent, "BP 140/90. left the gas on")
    assert {(e["type"], e["alert_level"]) for e in store.entries("P1")} == {("measurement", "low"), ("safety_incident", "high")}
    assert len(out["metadata"]["logged"]) == 2


async def test_the_ai_can_raise_the_level_but_never_lower_it(world):
    agent, store, llm, _ = world
    llm.entities["symptoms"] = [{"name": "chest pain", "severity": "mild", "context": ""}]
    out = await run(agent, "pain in chhati")
    assert out["metadata"]["context"]["highest_alert"] == "critical"
    llm.entities["symptoms"] = []
    out = await run(agent, "chest pain")
    assert out["metadata"]["context"]["highest_alert"] == "critical"


async def test_suicidal_message_gets_only_the_fixed_reply(world):
    agent, store, llm, _ = world
    out = await run(agent, "I want to die", by="Robert Johnson")
    assert "14416" in out["urgent"]["text"] and llm.replies == 0
