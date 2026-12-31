"""Dose records: what was due, and what a person has said about it."""

from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from backend.core import doses as D
from backend.core.clock import local_day, utcnow
from backend.services.care import get_care

router = APIRouter()


class DoseAnswer(BaseModel):
    dose_id: str
    # "waiting" clears a wrong tap
    status: Literal["taken", "skipped", "not_sure", "waiting"]
    logged_by: str = ""


def _patient(patient_id: str) -> dict:
    patient = get_care().store.patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.get("/patient/{patient_id}/doses")
def get_doses(patient_id: str, date_from: Optional[date] = None, date_to: Optional[date] = None):
    """Dose records for a range of the patient's own days. Today when no dates are given."""
    care, patient = get_care(), _patient(patient_id)
    today = local_day(utcnow(), care.tz(patient))
    first = date_from.isoformat() if date_from else today
    last = date_to.isoformat() if date_to else max(today, first)
    return {"patient_id": patient_id, "timezone": care.tz(patient), "today": today, "doses": care.doses_between(patient, first, last)}


@router.put("/patient/{patient_id}/doses")
def answer_dose(patient_id: str, answer: DoseAnswer):
    """Record what a person said about one dose. Sending the same answer twice changes nothing."""
    care = get_care()
    _patient(patient_id)
    dose = care.store.get("Dose", answer.dose_id)
    if not dose or dose["patient_id"] != patient_id:
        raise HTTPException(status_code=404, detail="Dose not found")
    return {"status": "success", "dose": care.set_status(answer.dose_id, answer.status, answer.logged_by, "web")}


@router.post("/patient/{patient_id}/medications/{medication_name}/taken")
def log_medication_taken(patient_id: str, medication_name: str, scheduled: Optional[str] = None, logged_by: Optional[str] = None):
    """Mark today's dose taken, or log one of an as-needed medicine when no time is given."""
    care, patient = get_care(), _patient(patient_id)
    med = next((m for m in care.store.medicines(patient_id) if m["name"] == medication_name), None)
    if not med:
        raise HTTPException(status_code=404, detail="Medication not found")
    if scheduled:
        today = local_day(utcnow(), care.tz(patient))
        care.sync_doses(patient)
        dose = care.set_status(D.dose_id(patient_id, medication_name, today, scheduled), D.TAKEN, logged_by or "", "web")
        if not dose:
            raise HTTPException(status_code=404, detail="No dose at that time today")
    else:
        care.log_event(patient, "medication_taken", f"Took {D.label(med)}", logged_by or "", metadata={"medication": medication_name})
    return {"status": "success", "message": f"Logged {medication_name} as taken"}


@router.get("/patient/{patient_id}/medications/adherence/today")
def get_todays_adherence(patient_id: str):
    """Names of medicines with a dose taken today. Kept for the old Streamlit app; use /doses instead."""
    care, patient = get_care(), _patient(patient_id)
    today = local_day(utcnow(), care.tz(patient))
    taken = {d["medicine"] for d in care.doses_between(patient, today, today) if d["status"] == D.TAKEN}
    return {"status": "success", "medications_taken_today": sorted(taken)}
