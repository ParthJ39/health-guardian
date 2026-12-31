"""The family's evening message, written by plain rules."""

from collections import Counter
from datetime import datetime
from itertools import groupby
from typing import Dict, List

from backend.core import doses as D

_WORDS = {D.TAKEN: "taken", D.SKIPPED: "skipped", D.NOT_SURE: "not sure", D.NO_REPLY: "no reply", D.NOT_ASKED: "nobody was asked"}


def _part(time: str) -> str:
    h = int(time[:2])
    return "Morning" if h < 12 else "Afternoon" if h < 17 else "Evening" if h < 21 else "Night"


def evening_summary(name: str, day: str, doses: List[Dict], entries: List[Dict]) -> str:
    """`doses` for that day; `entries` for the last 7 days (only `day`'s symptoms are listed, the rest are counted)."""
    lines = [f"{name}'s day, {datetime.fromisoformat(day).strftime('%-d %B')}"]
    for time, group in groupby(sorted(doses, key=lambda d: d["time"]), key=lambda d: d["time"]):
        group = list(group)
        statuses = {d["status"] for d in group}
        title = f"{_part(time)} medicines ({time})"
        if len(statuses) == 1:
            status = group[0]["status"]
            mark = "✓" if status == D.TAKEN else "○"
            lines.append(f"{mark} {title}: {_WORDS.get(status, 'not answered yet')}")
        else:
            lines.append(f"○ {title}: " + ", ".join(f"{d['label']} {_WORDS.get(d['status'], 'not answered yet')}" for d in group))
    if not doses:
        lines.append("No medicines were due.")
    if any(d["status"] == D.NO_REPLY for d in doses):
        lines.append("No reply doesn't mean they were missed.")
    symptoms = [e for e in entries if e.get("kind") == "Symptom"]
    today = [e for e in symptoms if e["timestamp"][:10] == day]
    if today:
        week = Counter(e["name"].lower() for e in symptoms)
        seen = dict.fromkeys(e["name"].lower() for e in today)
        lines.append("Mentioned today: " + ", ".join(f"{s} ({week[s]} times this week)" if week[s] > 1 else s for s in seen))
    for e in entries:
        if e.get("type") == "safety_incident" and e["timestamp"][:10] == day:
            lines.append(f"Safety: {e['description']}")
    return "\n".join(lines)
