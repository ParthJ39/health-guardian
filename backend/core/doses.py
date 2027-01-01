"""Rules about doses: when they are due, what an answer means, which dose a message is about.

One rule sits above all others: record only what a person has actually confirmed.
"""

import re
from datetime import date, datetime, timedelta
from typing import Dict, List, Optional

from backend.core.clock import day_before, from_text, local_day, local_moment, to_utc_text

WAITING, TAKEN, NOT_SURE, SKIPPED, NO_REPLY, NOT_ASKED = (
    "waiting", "taken", "not_sure", "skipped", "no_reply", "not_asked")
ANSWERS = (TAKEN, NOT_SURE, SKIPPED)  # a person said so
UNANSWERED = (WAITING, NO_REPLY, NOT_ASKED)  # nobody has said
STATUSES = ANSWERS + UNANSWERED

LATE_AFTER = timedelta(minutes=60)
ANSWER_WINDOW = timedelta(hours=24)
EARLY_WINDOW = timedelta(minutes=90)

# Said instead of a name: "took my medicines", "dawai le li"
GENERIC_NAMES = {
    "", "medicine", "medicines", "medication", "medications", "meds", "med", "tablet", "tablets", "pill", "pills", "dose",
    "doses", "it", "them", "dawa", "dawai", "davai", "dava", "goli", "goliyan", "all medicines", "all", "दवा", "दवाई", "गोली",
}


DAY_NAMES = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# Changing any of these changes what a reminder would ask, so the person confirms it.
SCHEDULE_FIELDS = ("dosage", "time_schedule", "repeat", "weekdays", "end_date", "active")


def describe(med: Dict) -> str:
    """The schedule in words. 'Every day' is always spelled out: a weekly medicine reminded daily would be dangerous."""
    times = " and ".join(sorted(set(med.get("time_schedule") or [])))
    repeat = med.get("repeat") or "daily"
    if repeat == "as_needed":
        words = "only when needed, no reminders"
    elif not times:
        words = "no set times, no reminders"
    elif repeat == "weekdays":
        words = f"only on {' and '.join(DAY_NAMES[d] for d in sorted(med.get('weekdays') or []))} at {times}"
    else:
        words = f"every day at {times}"
    if med.get("end_date"):
        words += f", until {date.fromisoformat(str(med['end_date'])[:10]).strftime('%-d %B %Y')}"
    if med.get("food"):
        words += {"before": ", before food", "after": ", after food", "with": ", with food"}.get(med["food"], "")
    return words


def dose_id(patient_id: str, medicine: str, day: str, hhmm: str) -> str:
    return f"{patient_id}|{medicine}|{day}|{hhmm}"


def times_on(med: Dict, day: str) -> List[str]:
    """The times this medicine is due on a given day (patient's calendar)."""
    if med.get("active") is False or med.get("repeat") == "as_needed":
        return []
    if med.get("end_date") and day > str(med["end_date"])[:10]:
        return []
    if med.get("repeat") == "weekdays" and date.fromisoformat(day).weekday() not in (med.get("weekdays") or []):
        return []
    return sorted(set(med.get("time_schedule") or []))


def planned(patient_id: str, med: Dict, day: str, tz: str) -> List[Dict]:
    """New dose records for one medicine on one day.

    Doses due before the medicine (or its latest change) was entered are left out, so a medicine
    added at midday starts with its next time.
    """
    start = med.get("effective_from")
    out = []
    for hhmm in times_on(med, day):
        due = to_utc_text(local_moment(day, hhmm, tz))
        if start and due < start:
            continue
        out.append({
            "id": dose_id(patient_id, med["name"], day, hhmm), "patient_id": patient_id, "medicine": med["name"],
            "label": label(med), "dosage": med.get("dosage") or "", "date": day, "time": hhmm, "due": due,
            "status": WAITING, "by": "", "answered_at": "", "asks": 0, "laters": 0, "next_at": "", "history": "[]",
        })
    return out


def label(med: Dict) -> str:
    """'Dolo 650 (paracetamol)': the brand on the strip plus what is in it."""
    name = med.get("brand") or med["name"]
    ingredient = (med.get("ingredient") or "").strip()
    if ingredient and ingredient.lower() not in name.lower() and len(ingredient) <= 60:
        return f"{name} ({ingredient.lower()})"
    return name


def _key(name: str) -> str:
    return re.sub(r"[^\w]+", " ", (name or "").lower()).strip()


def same_medicine(said: str, med: Dict) -> bool:
    """'metformin 500mg', 'Dolo' and the ingredient all find the medicine; half a word does not."""
    said_words = [w for w in _key(said).split() if not re.fullmatch(r"\d+(mg|mcg|ml|g)?|mg|tablet|tab|capsule", w)]
    if not said_words:
        return False
    for known in (med.get("medicine") or med.get("name"), med.get("brand"), med.get("ingredient"), med.get("label")):
        words = _key(known or "").split()
        if words and all(w in words for w in said_words):
            return True
    return False


def is_generic(name: str) -> bool:
    return re.sub(r"^(my|his|her|the|all|morning|evening|night|afternoon) ", "", _key(name)) in GENERIC_NAMES or _key(name) in GENERIC_NAMES


def about_patient(patient: Dict, by: str, person: str) -> bool:
    """Is the person a dose was reported for the patient? Only a clear mismatch says no.

    `person` is he, she, sender ("I took mine") or not_said. Someone else of the same gender can't be told apart.
    """
    if person == "sender":
        return not by or by == patient["name"]
    gender = (patient.get("gender") or "").lower()
    return not (person == "she" and gender == "male" or person == "he" and gender == "female")


def was_open(dose: Dict, at: datetime, message_id: str = "") -> bool:
    """Had nobody answered this dose at that moment? A message can be read long after it was written.

    A dose this same message already answered counts as open, so reading it again finds the same dose.
    """
    return (dose["status"] in UNANSWERED or bool(dose.get("answered_at")) and from_text(dose["answered_at"]) > at
            or bool(message_id) and dose.get("message_id") == message_id)


def candidates(doses: List[Dict], at: datetime, message_id: str = "") -> List[Dict]:
    """Doses that were open when a message was written: due in the 24 hours before it, or within 90 minutes after."""
    return sorted(
        (d for d in doses if was_open(d, at, message_id) and at - ANSWER_WINDOW <= from_text(d["due"]) <= at + EARLY_WINDOW),
        key=lambda d: d["due"],
    )


def day_words(day: str, today: str) -> str:
    """' yesterday' or ' on 31 December'. Nothing for today."""
    if day == today:
        return ""
    return " yesterday" if day == day_before(today) else f" on {date.fromisoformat(day).strftime('%-d %B')}"


def can_answer(dose: Dict, now: datetime) -> bool:
    return now - from_text(dose["due"]) <= ANSWER_WINDOW


def is_late(dose: Dict, now: datetime) -> bool:
    return dose["status"] in UNANSWERED and now - from_text(dose["due"]) >= LATE_AFTER


def days_to_prepare(now: datetime, tz: str, back: int = 7) -> List[str]:
    """Today and the days the backend may have been off for."""
    today = date.fromisoformat(local_day(now, tz))
    return [(today - timedelta(days=n)).isoformat() for n in range(back, -1, -1)]


def validate_schedule(med: Dict) -> Optional[str]:
    """What is wrong with a schedule, in words, or None."""
    for t in med.get("time_schedule") or []:
        if not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t):
            return f"'{t}' is not a time like 08:00"
    repeat = med.get("repeat") or "daily"
    if repeat not in ("daily", "weekdays", "as_needed"):
        return "repeat must be daily, weekdays or as_needed"
    if repeat == "weekdays" and not (med.get("weekdays") and all(isinstance(d, int) and 0 <= d <= 6 for d in med["weekdays"])):
        return "Choose at least one day of the week"
    if med.get("end_date"):
        try:
            date.fromisoformat(str(med["end_date"])[:10])
        except ValueError:
            return "The end date is not a date"
    return None
