"""When doses are due and which dose a message is about."""
from datetime import datetime, timezone

import pytest

from backend.core import doses as D
from backend.core.clock import from_text, local_day, local_text, to_utc_text


def at(text):
    return datetime.fromisoformat(text).astimezone(timezone.utc)


def dose(medicine="Metformin", due="2026-12-31T08:00:00+05:30", status="waiting", **more):
    return {"id": f"{medicine}{due}", "medicine": medicine, "due": to_utc_text(at(due)), "status": status, **more}


def test_day_is_the_patients_day_not_the_servers():
    # 01:00 in India is still the day before in UTC
    assert local_day(at("2026-12-31T01:00:00+05:30"), "Asia/Kolkata") == "2026-12-31"
    assert local_text(at("2026-12-31T02:30:00+00:00"), "Asia/Kolkata") == "2026-12-31T08:00:00+05:30"


def test_two_doses_of_one_medicine_are_two_records():
    med = {"name": "Metformin", "time_schedule": ["20:00", "08:00"], "dosage": "500mg"}
    ids = [d["id"] for d in D.planned("P1", med, "2026-12-31", "Asia/Kolkata")]
    assert ids == ["P1|Metformin|2026-12-31|08:00", "P1|Metformin|2026-12-31|20:00"]


def test_medicine_added_at_midday_starts_with_its_next_time():
    med = {"name": "X", "time_schedule": ["08:00", "20:00"], "effective_from": to_utc_text(at("2026-12-31T13:00:00+05:30"))}
    assert [d["time"] for d in D.planned("P1", med, "2026-12-31", "Asia/Kolkata")] == ["20:00"]


@pytest.mark.parametrize("med,day,expected", [
    ({"repeat": "weekdays", "weekdays": [3]}, "2026-12-31", ["08:00"]),  # a Thursday
    ({"repeat": "weekdays", "weekdays": [3]}, "2027-01-01", []),
    ({"repeat": "as_needed"}, "2026-12-31", []),
    ({"end_date": "2026-12-31"}, "2026-12-31", ["08:00"]),
    ({"end_date": "2026-12-31"}, "2027-01-01", []),
    ({"active": False}, "2026-12-31", []),
])
def test_which_days(med, day, expected):
    assert D.times_on({"name": "X", "time_schedule": ["08:00"], **med}, day) == expected


def test_label_shows_brand_and_ingredient():
    assert D.label({"name": "Dolo 650", "ingredient": "Paracetamol"}) == "Dolo 650 (paracetamol)"
    assert D.label({"name": "Dolo 650", "brand": "Calpol 650", "ingredient": "Paracetamol"}) == "Calpol 650 (paracetamol)"
    assert D.label({"name": "Metformin", "ingredient": "metformin"}) == "Metformin"


@pytest.mark.parametrize("said,med,yes", [
    ("metformin", {"medicine": "Metformin"}, True), ("Metformin 500mg", {"medicine": "Metformin"}, True),
    ("dolo", {"medicine": "Dolo 650"}, True), ("paracetamol", {"medicine": "Dolo 650", "ingredient": "Paracetamol"}, True),
    ("met", {"medicine": "Metformin"}, False), ("500mg", {"medicine": "Metformin"}, False),
    ("metoprolol", {"medicine": "Metformin"}, False),
])
def test_same_medicine(said, med, yes):
    assert D.same_medicine(said, med) is yes


def test_candidates_cover_the_last_day_and_the_next_90_minutes():
    now = at("2026-12-31T19:00:00+05:30")
    all_doses = [
        dose(due="2026-12-30T18:00:00+05:30"),  # 25 hours ago
        dose(due="2026-12-30T20:00:00+05:30", status="no_reply"),
        dose(due="2026-12-31T08:00:00+05:30", status="taken"),
        dose(due="2026-12-31T20:00:00+05:30"),
        dose(due="2026-12-31T21:00:00+05:30"),  # 2 hours ahead
    ]
    assert [from_text(d["due"]) for d in D.candidates(all_doses, now)] == [at("2026-12-30T20:00:00+05:30"), at("2026-12-31T20:00:00+05:30")]


@pytest.mark.parametrize("said,yes", [("my medicines", True), ("dawai", True), ("", True), ("Metformin", False)])
def test_generic_names(said, yes):
    assert D.is_generic(said) is yes


@pytest.mark.parametrize("med,ok", [
    ({"time_schedule": ["08:00"]}, True), ({"time_schedule": ["8:00"]}, False), ({"time_schedule": ["25:00"]}, False),
    ({"repeat": "weekdays", "weekdays": []}, False), ({"end_date": "tomorrow"}, False),
])
def test_validate_schedule(med, ok):
    assert (D.validate_schedule(med) is None) is ok
