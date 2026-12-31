"""Adding, changing and confirming medicines."""
import json

import pytest

from backend.core.doses import describe
from backend.services.care import AlreadyListed, CareService
from tests.fakes import Clock, MemoryStore


@pytest.fixture
def world():
    store, clock = MemoryStore(), Clock("2026-12-31T13:00:00+05:30")
    store.add_patient()
    care = CareService(store, clock)
    return care, store, store.patient("P1"), clock


def med(store, name="Dolo"):
    return next(m for m in store.medicines("P1") if m["name"] == name)


def test_a_new_medicine_waits_for_confirmation_and_starts_with_its_next_time(world):
    care, store, p, _ = world
    care.add_medicine(p, {"name": "Dolo", "dosage": "650 mg", "time_schedule": ["08:00", "20:00"]}, "Linda")
    assert med(store)["confirm"] == "pending" and med(store)["added_by"] == "Linda"
    assert [d["time"] for d in care.sync_doses(p)] == ["20:00"]


def test_the_same_medicine_twice_is_refused_but_another_strength_is_fine(world):
    care, store, p, _ = world
    care.add_medicine(p, {"name": "Thyronorm", "dosage": "50 mcg"})
    with pytest.raises(AlreadyListed):
        care.add_medicine(p, {"name": "thyronorm", "dosage": "50 mcg"})
    care.add_medicine(p, {"name": "Thyronorm", "dosage": "25 mcg", "strength": "25 mcg"})
    assert [m["name"] for m in store.medicines("P1")] == ["Thyronorm", "Thyronorm 25 mcg"]


def test_with_nobody_connected_a_change_applies_at_once(world):
    care, store, p, _ = world
    store.has_medicine(name="Dolo", times=["08:00", "20:00"])
    care.change_medicine(p, "Dolo", {"time_schedule": ["21:00"]}, "Linda")
    assert med(store)["time_schedule"] == ["21:00"] and not med(store)["pending"]


def test_with_reminders_on_the_old_schedule_runs_until_the_yes(world):
    care, store, p, _ = world
    care.reminders_on = lambda patient: True
    store.has_medicine(name="Dolo", times=["20:00"])
    care.change_medicine(p, "Dolo", {"time_schedule": ["21:00"], "prescribing_doctor": "Dr. Rao"}, "Linda")
    assert med(store)["time_schedule"] == ["20:00"] and med(store)["confirm"] == "change_pending"
    assert med(store)["prescribing_doctor"] == "Dr. Rao"  # not part of the schedule: no need to wait
    assert [d["time"] for d in care.sync_doses(p) if d["date"] == "2026-12-31"][-1] == "20:00"
    care.change_medicine(p, "Dolo", {"dosage": "500 mg"}, "Linda")  # a second change joins the first
    assert json.loads(med(store)["pending"]) == {"time_schedule": ["21:00"], "dosage": "500 mg"}
    care.confirm_medicine(p, "Dolo", True, "Robert")
    assert med(store)["time_schedule"] == ["21:00"] and med(store)["dosage"] == "500 mg" and med(store)["confirm"] == "yes"
    assert [d["time"] for d in care.sync_doses(p) if d["status"] == "waiting" and d["due"] > "2026-12-31T08"] == ["21:00"]


def test_a_disputed_change_keeps_the_confirmed_schedule(world):
    care, store, p, _ = world
    care.reminders_on = lambda patient: True
    store.has_medicine(name="Dolo", times=["20:00"])
    care.change_medicine(p, "Dolo", {"time_schedule": ["21:00"]}, "Linda")
    care.confirm_medicine(p, "Dolo", False, "Robert")
    assert med(store)["time_schedule"] == ["20:00"] and med(store)["confirm"] == "change_disputed"
    assert "Robert" in med(store)["confirm_note"]


def test_a_brand_swap_keeps_the_history(world):
    care, store, p, clock = world
    store.has_medicine(name="Dolo 650", times=["08:00", "20:00"], ingredient="Paracetamol")
    morning = next(d for d in care.sync_doses(p) if d["time"] == "08:00")
    care.set_status(morning["id"], "taken", "Linda")
    care.change_medicine(p, "Dolo 650", {"brand": "Calpol 650"}, "Linda")
    labels = {d["time"]: d["label"] for d in care.sync_doses(p)}
    assert labels == {"08:00": "Dolo 650 (paracetamol)", "20:00": "Calpol 650 (paracetamol)"}
    assert med(store, "Dolo 650")["confirm"] == "yes"


@pytest.mark.parametrize("schedule,words", [
    ({"time_schedule": ["20:00", "08:00"]}, "every day at 08:00 and 20:00"),
    ({"time_schedule": ["08:00"], "repeat": "weekdays", "weekdays": [3, 0]}, "only on Monday and Thursday at 08:00"),
    ({"time_schedule": ["08:00"], "repeat": "as_needed"}, "only when needed, no reminders"),
    ({"time_schedule": ["08:00"], "end_date": "2027-01-05", "food": "after"}, "every day at 08:00, until 5 January 2027, after food"),
    ({}, "no set times, no reminders"),
])
def test_schedule_in_words(schedule, words):
    assert describe(schedule) == words


def test_fixing_a_disputed_medicine_asks_again(world):
    care, store, p, _ = world
    care.reminders_on = lambda patient: True
    care.add_medicine(p, {"name": "Dolo", "dosage": "650 mg", "time_schedule": ["20:00"]}, "Linda")
    care.confirm_medicine(p, "Dolo", False, "Robert")
    assert med(store)["confirm"] == "disputed"
    care.change_medicine(p, "Dolo", {"brand": "Calpol"}, "Linda")
    assert med(store)["confirm"] == "pending"
