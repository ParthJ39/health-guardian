"""What to ask the doctor: plain rules over prescriptions, what is taken, and what was reported.

Each question carries its chain, the facts it came from, so anyone can check it. The rules show a
difference and suggest a question. They never say who is right, and never advise a change.
"""

import hashlib
import json
import re
from datetime import date
from typing import Callable, Dict, List, Optional

from backend.core.doses import describe, label, same_medicine
from backend.services.medicine_list import base_ingredients

NOTHING_FOUND = "Nothing to ask about in what's been saved here."


def doctor_key(name: str) -> str:
    """'Dr. Mehta', 'dr mehta' and 'Mehta' are one doctor."""
    return " ".join(w for w in re.findall(r"[^\W_]+", (name or "").lower()) if w not in ("dr", "doctor", "prof"))


def doctor_name(name: str) -> str:
    name = " ".join((name or "").split())
    return name if not name or re.match(r"(?i)(dr|doctor|prof)\b", name) else f"Dr. {name}"


def nice_date(day: str) -> str:
    return date.fromisoformat(day[:10]).strftime("%-d %b %Y") if day else "no date"


def _contents(med: Dict) -> List[str]:
    return base_ingredients(med.get("ingredient") or med["name"])


def same(a: Dict, b: Dict) -> bool:
    """The same medicine by name or by what is in it."""
    return a["name"].lower() == b["name"].lower() or _contents(a) == _contents(b) or same_medicine(a["name"], b) or same_medicine(b["name"], a)


def amount(text: str) -> Optional[tuple]:
    """'500mg', '500 MG' and '0.5 g' are equal. None when it is not one plain amount."""
    m = re.fullmatch(r"([\d.]+) ?(mcg|µg|ug|mg|g|ml|iu|units?|%)", (text or "").lower().replace(",", "").strip())
    try:
        number = float(m[1]) if m else None
    except ValueError:
        number = None
    if number is None:
        return None
    return {"g": (number * 1000, "mg"), "mcg": (number / 1000, "mg"), "µg": (number / 1000, "mg"), "ug": (number / 1000, "mg"),
            "unit": (number, "units"), "iu": (number, "units")}.get(m[2], (number, m[2]))


def differ(a: str, b: str) -> bool:
    """Only when both are clear. An unclear amount is no reason to raise a question."""
    x, y = amount(a), amount(b)
    return bool(x and y and (x[1] != y[1] or abs(x[0] - y[0]) > 1e-9))


def questions(taken: List[Dict], prescriptions: List[Dict], symptoms: List[Dict], side_effects: Callable[[str], List[str]],
              asked: List[Dict] = ()) -> List[Dict]:
    """taken: current medicines. prescriptions: {doctor, date, medicines: [{name, dosage, timing, ingredient}]}.
    symptoms: recent ones, {name}. asked: questions someone wrote, {id, description, timestamp, logged_by}."""
    out: List[Dict] = []
    taken = [m for m in taken if m.get("active") is not False]
    ordered = sorted(prescriptions, key=lambda p: (p.get("date") or "", p.get("at") or ""))
    latest = {doctor_key(p["doctor"]): p for p in ordered}  # each doctor's newest is their current one

    def add(kind: str, title: str, question: str, chain: List[str], facts):
        qid = hashlib.sha256(json.dumps([kind, facts], sort_keys=True).encode()).hexdigest()[:12]
        out.append({"id": qid, "kind": kind, "title": title, "question": question, "chain": chain})

    def line(p: Dict, m: Dict) -> str:
        return f"{doctor_name(p['doctor'])}, {nice_date(p.get('date'))}: {' '.join(x for x in (m['name'], m.get('dosage')) if x)}" + (
            f", {m['timing']}" if m.get("timing") else "")

    def taking(m: Dict) -> str:
        return f"Taking: {' '.join(x for x in (label(m), m.get('dosage')) if x)}, {describe(m)}"

    # ---------- prescriptions against each other ----------
    seen: List[Dict] = []
    compared: List[Dict] = []
    for p in latest.values():
        for m in p["medicines"]:
            if any(same(m, s) for s in seen):
                continue
            seen.append(m)
            on = [(q, n) for q in latest.values() for n in q["medicines"] if same(m, n)]
            doctors = sorted({doctor_name(q["doctor"]) for q, _ in on})
            if len({doctor_key(q["doctor"]) for q, _ in on}) < 2:
                continue
            chain = [line(q, n) for q, n in on] + [taking(t) for t in taken if same(t, m)]
            facts = sorted([doctor_key(q["doctor"]), (n.get("dosage") or "").lower()] for q, n in on)
            if any(differ(a[1].get("dosage"), b[1].get("dosage")) for a in on for b in on):
                compared.append(m)
                add("doses_differ", f"{m['name']}: two prescriptions give different doses", "Which dose is current?", chain, [_contents(m), facts])
            else:
                add("two_doctors", f"{m['name']}: listed by {' and '.join(doctors)}", "Are both meant, or is it one medicine written twice?", chain,
                    [_contents(m), facts])

    # ---------- what is taken against the prescriptions ----------
    for t in taken:
        listed = [(p, m) for p in ordered for m in p["medicines"] if same(t, m)]
        if not listed:
            if prescriptions:
                add("no_prescription", f"{label(t)}: no prescription saved for this", "Is it still needed?" if t.get("prescribing_doctor") else "Who prescribed it, and is it still needed?",
                    [taking(t)] + ([f"The family entered {doctor_name(t['prescribing_doctor'])} as the doctor"] if t.get("prescribing_doctor") else []), [t["name"]])
            continue
        p, m = listed[-1]
        if differ(t.get("dosage"), m.get("dosage")) and not any(same(t, c) for c in compared):
            add("taken_differs", f"{label(t)}: the dose being taken differs from the prescription", "Which dose is right?", [line(p, m), taking(t)],
                [t["name"], t.get("dosage"), m.get("dosage")])
        if not any(same(t, n) for q in latest.values() for n in q["medicines"]):
            now = latest[doctor_key(p["doctor"])]
            add("dropped", f"{label(t)}: not on {doctor_name(p['doctor'])}'s latest prescription", "Is it still needed?",
                [line(p, m), f"{doctor_name(now['doctor'])}, {nice_date(now.get('date'))}: not listed", taking(t)], [t["name"], now.get("date")])

    for i, a in enumerate(taken):
        for b in taken[i + 1:]:
            both = [x for x in _contents(a) if x in _contents(b)]
            if both:
                add("same_ingredient", f"{label(a)} and {label(b)} both contain {' and '.join(both)}", "Are both meant to be taken?", [taking(a), taking(b)],
                    sorted([a["name"], b["name"]]))

    # ---------- what was reported against what is taken ----------
    effects = {t["name"]: [e.lower() for e in side_effects(t["name"])] for t in taken}
    counts: Dict[str, int] = {}
    for s in symptoms:
        counts[s["name"].lower()] = counts.get(s["name"].lower(), 0) + 1
    for name, times in counts.items():
        meds = [t for t in taken if any(name in e or e in name for e in effects[t["name"]])]
        if len(meds) < 2:
            continue
        by = {t["name"]: next((doctor_name(p["doctor"]) for p in reversed(ordered) for m in p["medicines"] if same(t, m)),
                              doctor_name(t.get("prescribing_doctor") or "")) for t in meds}
        doctors = {doctor_key(d) for d in by.values() if d}
        add("symptom", f"{name.capitalize()} is listed as a side effect for {len(meds)} of these medicines" + (
            f", from {len(doctors)} doctors" if len(doctors) > 1 else ""), f"Could the {name} be related to any of these?",
            [f"Reported {times} time{'s' if times > 1 else ''} in the last 30 days: {name}"] + [
                f"{taking(t)}{' (' + by[t['name']] + ')' if by[t['name']] else ''}" for t in meds], [name, sorted(by)])

    for e in asked:
        out.append({"id": e["id"], "kind": "asked", "title": e["description"], "question": "",
                    "chain": [f"Asked by {e.get('logged_by') or 'someone'}, {nice_date(e['timestamp'])}"]})
    return out
