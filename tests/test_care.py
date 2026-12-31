"""Changing doses and keeping messages, on the in-memory store and, when it runs, on real Neo4j."""
import json
import uuid

import pytest

from backend.services.care import CareService
from tests.fakes import Clock, MemoryStore


def neo4j_store(pid):
    try:
        from backend.services.care_store import CareStore
        store = CareStore()
    except Exception as e:
        pytest.skip(f"Neo4j is not running: {type(e).__name__}")
    store.neo4j.create_patient({"id": pid, "name": "Test Person", "age": 70, "gender": "Other", "emergency_contact": "",
                                "care_circle": ["Linda"], "timezone": "Asia/Kolkata"})
    store.neo4j.add_medication(pid, {"name": f"Testmed {pid}", "dosage": "5mg", "time_schedule": ["08:00", "20:00"],
                                     "effective_from": "2026-12-31T00:00:00+00:00"})
    return store


@pytest.fixture(params=["memory", pytest.param("neo4j", marks=pytest.mark.neo4j)])
def world(request):
    clock = Clock("2026-12-31T08:05:00+05:30")
    if request.param == "memory":
        store, pid, med = MemoryStore(), "P1", "Metformin"
        store.add_patient()
        store.add_medicine(times=["08:00", "20:00"])
        yield CareService(store, clock), store, store.patient(pid), med, clock
        return
    pid = f"TEST-{uuid.uuid4().hex[:8]}"
    store = neo4j_store(pid)
    try:
        yield CareService(store, clock), store, store.patient(pid), f"Testmed {pid}", clock
    finally:
        store._run("MATCH (p:Patient {id: $id}) OPTIONAL MATCH (p)-[]->(n) WHERE NOT n:Medication DETACH DELETE n, p", id=pid)
        store._run("MATCH (m:Medication {name: $n}) DETACH DELETE m", n=f"Testmed {pid}")


def test_dose_records_are_created_once(world):
    care, store, patient, med, clock = world
    first = care.sync_doses(patient)
    assert [(d["time"], d["status"]) for d in first] == [("08:00", "waiting"), ("20:00", "waiting")]
    assert len(care.sync_doses(patient)) == 2


def test_double_tap_makes_one_entry(world):
    care, store, patient, med, clock = world
    dose = care.sync_doses(patient)[0]
    care.set_status(dose["id"], "taken", "Linda")
    clock.forward(minutes=1)
    care.set_status(dose["id"], "taken", "Linda")
    care.set_status(dose["id"], "taken", "Kevin")
    entries = store.entries(patient["id"])
    assert [(e["type"], e["logged_by"]) for e in entries] == [("medication_taken", "Linda")]


def test_correction_replaces_the_entry_and_keeps_history(world):
    care, store, patient, med, clock = world
    dose = care.sync_doses(patient)[0]
    care.set_status(dose["id"], "taken", "Robert")
    care.set_status(dose["id"], "skipped", "Linda")
    saved = store.get("Dose", dose["id"])
    history = json.loads(saved["history"])
    assert saved["status"] == "skipped" and saved["by"] == "Linda"
    assert (history[0]["status"], history[0]["by"], history[0]["changed_by"]) == ("taken", "Robert", "Linda")
    assert [e["type"] for e in store.entries(patient["id"])] == ["medication_skipped"]


def test_yesterdays_dose_answered_today_stays_yesterdays(world):
    care, store, patient, med, clock = world
    care.sync_doses(patient)
    evening = f"{patient['id']}|{med}|2026-12-31|20:00"
    clock.set("2027-01-01T07:30:00+05:30")
    care.set_status(evening, "taken", "Linda")
    today = [d for d in care.sync_doses(patient) if d["date"] == "2027-01-01"]
    assert store.get("Dose", evening)["status"] == "taken"
    assert {d["status"] for d in today} == {"waiting"}


def test_schedule_change_keeps_answered_doses(world):
    care, store, patient, med, clock = world
    morning = care.sync_doses(patient)[0]
    care.set_status(morning["id"], "taken", "Linda")
    store.set_medicine(patient["id"], med, {"time_schedule": ["09:00", "21:00"], "effective_from": "2026-12-31T02:35:00+00:00"})
    assert [(d["time"], d["status"]) for d in care.sync_doses(patient)] == [("08:00", "taken"), ("09:00", "waiting"), ("21:00", "waiting")]


def test_backend_off_for_two_days_leaves_the_gap_visible(world):
    care, store, patient, med, clock = world
    care.sync_doses(patient)
    clock.set("2027-01-02T07:00:00+05:30")
    days = [d["date"] for d in care.sync_doses(patient)]
    assert days.count("2027-01-01") == 2


def test_matching_a_message_to_a_dose(world):
    care, store, patient, med, clock = world
    assert [d["time"] for d in care.match(patient, med)] == ["08:00"]
    clock.set("2026-12-31T19:00:00+05:30")
    assert [d["time"] for d in care.match(patient, "my medicines")] == ["08:00", "20:00"]
    assert care.match(patient, "aspirin") == []


def test_undo_removes_entries_reopens_doses_and_keeps_the_words(world):
    care, store, patient, med, clock = world
    dose = care.sync_doses(patient)[0]
    message = care.keep_message(patient["id"], "took it, feeling dizzy", "Robert", "telegram", "77")
    assert care.keep_message(patient["id"], "took it, feeling dizzy", "Robert", "telegram", "77") is None  # delivered twice
    care.log_symptom(patient, {"name": "dizziness"}, message["text"], "Robert", message["id"])
    care.set_status(dose["id"], "taken", "Robert", message_id=message["id"])
    assert len(store.entries(patient["id"])) == 2
    assert care.undo_message(message["id"], "Robert")
    assert store.entries(patient["id"]) == []
    assert store.get("Dose", dose["id"])["status"] == "waiting"
    assert store.get("Message", message["id"])["text"] == "took it, feeling dizzy"


def test_times_are_saved_with_the_patients_offset(world):
    care, store, patient, med, clock = world
    care.log_event(patient, "note", "hello", "Linda")
    assert "08:05" in store.entries(patient["id"])[0]["timestamp"] and "+05:30" in store.entries(patient["id"])[0]["timestamp"]
