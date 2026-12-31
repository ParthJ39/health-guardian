"""The invented demo month."""
import json
from pathlib import Path

from data.recent_activity import build_activity


def test_demo_month_has_a_dose_record_for_every_dose_entry():
    patient = json.loads(Path("data/demo_patient.json").read_text())["patient"]
    symptoms, events, doses = build_activity(patient)
    linked = {e["dose_id"] for e in events if e.get("dose_id")}
    assert linked == {d["id"] for d in doses} and len(doses) == 30 * 4
    assert all("+05:30" in e["timestamp"] for e in events + symptoms)
    assert len({e["id"] for e in events}) == len(events)
