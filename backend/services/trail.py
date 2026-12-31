"""Saving prescriptions a person has checked, and building the questions for the doctor."""

from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

from backend.core import trail
from backend.core.clock import from_text, local_day, to_utc_text
from backend.core.doses import label, describe
from backend.services.care import new_id

PHOTOS = Path(__file__).resolve().parents[2] / "data" / "uploads"  # ignored by git, never leaves this computer
STATES = ("open", "hidden", "answered")


def photo_type(data: bytes) -> Optional[str]:
    """What the file really is, whatever its name says."""
    if data[:3] == b"\xff\xd8\xff":
        return "jpg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


class Trail:
    def __init__(self, care, side_effects: Callable[[str], List[str]], photos: Path = PHOTOS):
        self.care, self.store, self.side_effects, self.photos = care, care.store, side_effects, photos

    # ---------- prescriptions ----------

    def save(self, patient: Dict, data: Dict, by: str, photo: Optional[bytes] = None) -> Dict:
        """Save what a person confirmed, line by line. Never touches what the patient takes."""
        doctor = trail.doctor_name(data.get("doctor") or "")
        if not trail.doctor_key(doctor):
            raise ValueError("Enter the doctor's name")
        day = data.get("date") or ""
        try:
            written = date.fromisoformat(day)
        except ValueError:
            raise ValueError("Enter the date on the prescription")
        if written > date.fromisoformat(local_day(self.care.now(), self.care.tz(patient))):
            raise ValueError("The date is in the future")
        lines = [m for m in data.get("medicines") or [] if (m.get("name") or "").strip()]
        if not lines:
            raise ValueError("Confirm at least one medicine")
        if not all(m.get("confirmed") is True for m in lines):
            raise ValueError("Check and confirm each medicine first")
        prescription_id, ending = new_id(), ""
        if photo:
            ending = photo_type(photo) or ""
            if not ending:
                raise ValueError("The photo must be a JPEG, PNG or WebP image")
            self.photos.mkdir(parents=True, exist_ok=True)
            (self.photos / f"{prescription_id}.{ending}").write_bytes(photo)
        medicines = [{"position": i, "name": " ".join(m["name"].split()), "written": (m.get("written") or m["name"]).strip(),
                      "dosage": (m.get("dosage") or "").strip(), "timing": (m.get("timing") or "").strip(),
                      "ingredient": (m.get("ingredient") or "").strip(), "list_code": m.get("list_code") or ""} for i, m in enumerate(lines)]
        props = {"id": prescription_id, "patient_id": patient["id"], "doctor": doctor, "doctor_id": f"{patient['id']}|{trail.doctor_key(doctor)}",
                 "date": day, "photo": ending, "confirmed_by": by or "", "at": to_utc_text(self.care.now())}
        self.store.put_prescription(props, medicines)
        return {**props, "medicines": medicines}

    def get(self, patient_id: str, prescription_id: str) -> Optional[Dict]:
        return next((p for p in self.store.prescriptions(patient_id) if p["id"] == prescription_id), None)

    def photo(self, prescription: Dict) -> Optional[Path]:
        path = self.photos / f"{prescription['id']}.{prescription.get('photo')}"
        return path if prescription.get("photo") and path.exists() else None

    def remove(self, patient_id: str, prescription_id: str) -> bool:
        found = self.get(patient_id, prescription_id)
        if not found:
            return False
        path = self.photo(found)
        self.store.remove_prescription(prescription_id)
        if path:
            path.unlink()
        return True

    # ---------- questions ----------

    def questions(self, patient: Dict) -> Dict:
        now, tz, pid = self.care.now(), self.care.tz(patient), patient["id"]
        entries = self.store.entries(pid)
        month_ago = local_day(now - timedelta(days=30), tz)
        symptoms = [e for e in entries if e.get("kind") == "Symptom" and e["timestamp"][:10] >= month_ago]
        asked = [e for e in entries if e.get("type") == "question"]
        visits = [e["timestamp"] for e in entries if e.get("type") == "doctor_visit"]
        taken, prescriptions = [m for m in self.store.medicines(pid) if m.get("active") is not False], self.store.prescriptions(pid)
        states = {q["question_id"]: q for q in self.store.find("Question", patient_id=pid)}
        out = [{**q, "state": states.get(q["id"], {}).get("state", "open"), "note": states.get(q["id"], {}).get("note", "")}
               for q in trail.questions(taken, prescriptions, symptoms, self.side_effects, asked)]
        since = max(visits) if visits else None
        seen: Dict[str, int] = {}
        for e in entries:
            if e.get("kind") == "Symptom" and (from_text(e["timestamp"]) > from_text(since) if since else e["timestamp"][:10] >= month_ago):
                seen[e["name"].lower()] = seen.get(e["name"].lower(), 0) + 1
        return {
            "questions": sorted(out, key=lambda q: STATES.index(q["state"])), "prescriptions": len(prescriptions), "nothing": trail.NOTHING_FOUND,
            "taking": [f"{label(m)}{' ' + m['dosage'] if m.get('dosage') else ''}, {describe(m)}" for m in taken],
            "reported": [{"name": n, "times": c} for n, c in sorted(seen.items(), key=lambda x: -x[1])],
            "since": since[:10] if since else "", "side_effects_note": "Side effects come from a small demo list, not a clinical reference.",
        }

    def set_question(self, patient: Dict, question_id: str, state: str, note: str = "", by: str = "") -> None:
        if state not in STATES:
            raise ValueError("Unknown state")
        node = {"state": state, "note": note.strip(), "by": by, "at": to_utc_text(self.care.now())}
        node_id = f"{patient['id']}|{question_id}"
        if not self.store.create("Question", {"id": node_id, "patient_id": patient["id"], "question_id": question_id, **node}):
            self.store.update("Question", node_id, node)


def get_trail() -> Trail:
    from backend.services.care import get_care
    from backend.services.neo4j_service import get_neo4j_service
    return Trail(get_care(), get_neo4j_service().get_side_effects)

