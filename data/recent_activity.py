"""
Generate 30 days of invented daily activity for the demo patients.

Dates are relative to today so the dashboard and timeline are never empty, and a
fixed random seed gives the same story each time. Today's doses are left unlogged
so "Mark Taken" can be tried.

Stories to demo:
- PAT001 (Robert): dizziness gets more frequent in the last 10 days.
- ALZ001 (Meera): evening confusion/agitation, and evening doses often skipped.
"""

import json
import random
import sys
from datetime import datetime, time, timedelta
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent))
from backend.core.clock import local_moment, to_utc_text, zone  # noqa: E402
from backend.core.doses import SKIPPED, TAKEN, dose_id  # noqa: E402

DAYS = 30

# Chance a dose is skipped, by hour of the scheduled time
SKIP_RATE = {
    "PAT001": lambda hour: 0.04,
    "ALZ001": lambda hour: 0.25 if hour >= 18 else 0.06,
}

# (name, severities, hours, description, related medication, daily chance as f(days ago))
SYMPTOMS = {
    "PAT001": [
        ("dizziness", ["mild", "moderate"], (9, 10), "Lightheaded when standing up after morning medicines", "Lisinopril",
         lambda ago: 0.65 if ago <= 10 else 0.12),
        ("dry cough", ["mild"], (21, 23), "Dry, tickly cough at night", "Lisinopril", lambda ago: 0.15),
        ("nausea", ["mild"], (8, 9), "Queasy after breakfast", "Metformin", lambda ago: 0.10),
        ("fatigue", ["mild", "moderate"], (14, 17), "Tired in the afternoon, needed a nap", None, lambda ago: 0.12),
    ],
    "ALZ001": [
        ("confusion", ["mild", "moderate"], (17, 20), "Asked repeatedly what day it was and when her parents were coming", None,
         lambda ago: 0.35),
        ("agitation", ["moderate"], (18, 20), "Restless and pacing in the evening, settled with music", None, lambda ago: 0.25),
        ("sleep disturbance", ["mild", "moderate"], (1, 4), "Woke at night and walked around the house", None, lambda ago: 0.25),
        ("dizziness", ["mild"], (9, 11), "Unsteady after morning medicines", "Amlodipine", lambda ago: 0.10),
        ("ankle swelling", ["mild"], (19, 21), "Both ankles puffy by evening", "Amlodipine", lambda ago: 0.10),
    ],
}

# One-off events: (days ago, hour, type, alert level, description)
MILESTONES = {
    "PAT001": [
        (21, 11, "doctor_visit", "low", "Routine check-up. Continue current medicines, recheck in 6 weeks."),
        (3, 10, "note", "medium", "Held on to the wall after getting up quickly. Did not fall."),
    ],
    "ALZ001": [
        (18, 12, "doctor_visit", "low", "Neurology follow-up. Keep evenings quiet and routines fixed."),
        (6, 18, "safety_incident", "high", "Left the front door open and walked to the gate. Brought back by a neighbour."),
    ],
}


def build_activity(patient, now=None):
    """Return (symptoms, events, doses) as lists of property dicts."""
    tz = patient.get("timezone") or "Asia/Kolkata"
    now = now or datetime.now(zone(tz))
    pid = patient["id"]
    rng = random.Random(pid)
    symptoms, events, doses = [], [], []

    def at(ago, hour, minute):
        return datetime.combine(now.date() - timedelta(days=ago), time(hour, minute), tzinfo=zone(tz))

    circle = patient.get("care_circle") or [""]
    # The first person in the care circle is with the patient and logs most things.
    def who():
        return circle[0] if rng.random() < 0.8 else rng.choice(circle)

    def event(when, kind, description, level="low", **metadata):
        by = who()
        events.append({"id": f"seed:{pid}:{len(events)}", "type": kind, "description": description, "timestamp": when.isoformat(),
                       "alert_level": level, "metadata": json.dumps(metadata), "logged_by": by})
        return events[-1]

    for ago in range(DAYS, 0, -1):
        for med in patient["medications"]:
            for slot in med.get("time_schedule", []):
                hour, minute = map(int, slot.split(":"))
                name = med["name"]
                skipped = rng.random() < SKIP_RATE[pid](hour)
                delay = 0 if skipped else rng.choice([0, 0, 5, 10, 20, 45])
                when = at(ago, hour, minute) + timedelta(minutes=delay)
                day, status = (now.date() - timedelta(days=ago)).isoformat(), SKIPPED if skipped else TAKEN
                entry = event(when, "medication_skipped" if skipped else "medication_taken",
                              f"{'Skipped' if skipped else 'Took'} {name}", medication=name, scheduled=slot, date=day, status=status)
                record = dose_id(pid, name, day, slot)
                entry.update(id=f"dose:{record}", dose_id=record)
                doses.append({
                    "id": record, "patient_id": pid, "medicine": name, "label": name, "dosage": med.get("dosage", ""), "date": day,
                    "time": slot, "due": to_utc_text(local_moment(day, slot, tz)), "status": status, "by": entry["logged_by"],
                    "answered_at": to_utc_text(when), "asks": 0, "laters": 0, "next_at": "", "history": "[]", "channel": "web"})

        for name, severities, (start, end), description, medication, chance in SYMPTOMS[pid]:
            if rng.random() < chance(ago):
                symptoms.append({
                    "id": f"seed:{pid}:s{len(symptoms)}",
                    "name": name, "severity": rng.choice(severities), "description": description,
                    "timestamp": at(ago, rng.randint(start, end), rng.randrange(0, 60, 5)).isoformat(),
                    "duration": rng.choice(["30 minutes", "1 hour", "2 hours"]),
                    "context": "", "related_medication": medication, "logged_by": who(),
                })

        if ago % 3 == 0:
            systolic, diastolic = rng.randint(122, 146), rng.randint(74, 90)
            event(at(ago, 9, 0), "measurement", f"Blood pressure {systolic}/{diastolic} mmHg",
                  measurement="blood_pressure", value=f"{systolic}/{diastolic}")

    for ago, hour, kind, level, description in MILESTONES[pid]:
        event(at(ago, hour, 0), kind, description, level)
    return symptoms, events, doses


def load_recent_activity(session, patient):
    """Write the generated activity for one patient to Neo4j."""
    symptoms, events, doses = build_activity(patient)
    session.run("""
        MATCH (p:Patient {id: $id})
        UNWIND $rows AS row
        CREATE (p)-[:EXPERIENCED {date: datetime(row.timestamp), severity: row.severity}]->(s:Symptom {
            id: row.id, name: row.name, severity: row.severity, timestamp: datetime(row.timestamp),
            duration: row.duration, description: row.description, context: row.context,
            logged_by: row.logged_by})
        WITH s, row
        MATCH (m:Medication {name: row.related_medication})
        CREATE (s)-[:POSSIBLY_CAUSED_BY]->(m)
    """, id=patient["id"], rows=symptoms).consume()
    session.run("""
        MATCH (p:Patient {id: $id})
        UNWIND $rows AS row
        CREATE (p)-[:HAS_EVENT]->(:Event {
            id: row.id, dose_id: row.dose_id, type: row.type, description: row.description, timestamp: datetime(row.timestamp),
            alert_level: row.alert_level, metadata: row.metadata, logged_by: row.logged_by})
    """, id=patient["id"], rows=events).consume()
    session.run("""
        MATCH (p:Patient {id: $id})
        UNWIND $rows AS row
        CREATE (p)-[:HAS_DOSE]->(d:Dose) SET d = row
        WITH d MATCH (m:Medication {name: d.medicine}) CREATE (d)-[:OF]->(m)
    """, id=patient["id"], rows=doses).consume()
    print(f"6. Added last {DAYS} days: {len(symptoms)} symptoms, {len(events)} events, {len(doses)} doses")
