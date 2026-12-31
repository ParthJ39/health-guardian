"""Prescriptions, and the questions they raise."""

import asyncio
import logging
from typing import List, Literal, Optional

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, ValidationError

from backend.config import get_settings
from backend.services.care import get_care
from backend.services.llm_service import get_llm_service
from backend.services.trail import get_trail, photo_type

logger = logging.getLogger(__name__)
router = APIRouter()


class Line(BaseModel):
    name: str = Field(..., max_length=200)
    written: str = Field("", max_length=200, description="The name as it appears on the paper")
    dosage: str = Field("", max_length=100)
    timing: str = Field("", max_length=200)
    ingredient: str = Field("", max_length=500)
    list_code: str = Field("", max_length=50)
    confirmed: bool = Field(False, description="A person checked this line against the paper. Lines without it are refused")


class Checked(BaseModel):
    doctor: str = Field(..., max_length=200)
    date: str = Field(..., description="On the prescription, e.g. 2026-12-03")
    medicines: List[Line]
    logged_by: str = ""


class QuestionState(BaseModel):
    state: Literal["open", "hidden", "answered"]
    note: str = Field("", max_length=1000)
    logged_by: str = ""


def _patient(patient_id: str) -> dict:
    patient = get_care().store.patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


async def _image(file: UploadFile) -> bytes:
    limit = get_settings().max_upload_size
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(status_code=413, detail=f"The photo is larger than {limit // 1048576} MB")
    if not photo_type(data):
        raise HTTPException(status_code=400, detail="The photo must be a JPEG, PNG or WebP image")
    return data


@router.post("/prescriptions/read")
async def read_prescription(file: UploadFile = File(...)):
    """A draft from a photo, for a person to check. Nothing is saved, neither the draft nor the photo."""
    data = await _image(file)
    try:
        return await get_llm_service().draft_prescription(data, {"jpg": "image/jpeg"}.get(photo_type(data), f"image/{photo_type(data)}"))
    except Exception as e:
        logger.error("Could not read a prescription: %s", type(e).__name__)
        raise HTTPException(status_code=502, detail="Could not read the photo. You can type it in instead.")


@router.get("/patient/{patient_id}/prescriptions")
def list_prescriptions(patient_id: str):
    """Saved prescriptions, newest first, each with its medicines. `photo` is empty when there is none."""
    _patient(patient_id)
    return {"prescriptions": get_care().store.prescriptions(patient_id)}


@router.post("/patient/{patient_id}/prescriptions")
async def save_prescription(patient_id: str, prescription: str = Form(..., description="JSON, see `Checked`"), photo: Optional[UploadFile] = File(None)):
    """Save a checked prescription, with or without its photo. It never changes what the patient takes."""
    try:
        data = Checked.model_validate_json(prescription).model_dump()
    except ValidationError:
        raise HTTPException(status_code=422, detail="Some prescription details are missing or not valid")
    image = await _image(photo) if photo else None

    def save():
        return get_trail().save(_patient(patient_id), data, data["logged_by"], image)
    try:
        return {"prescription": await asyncio.to_thread(save)}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/patient/{patient_id}/prescriptions/{prescription_id}/photo")
def prescription_photo(patient_id: str, prescription_id: str):
    trail = get_trail()
    found = trail.get(patient_id, prescription_id)
    path = trail.photo(found) if found else None
    if not path:
        raise HTTPException(status_code=404, detail="No photo")
    return FileResponse(path)


@router.delete("/patient/{patient_id}/prescriptions/{prescription_id}")
def remove_prescription(patient_id: str, prescription_id: str):
    """Remove a prescription and its photo. What the patient takes stays as it is."""
    if not get_trail().remove(patient_id, prescription_id):
        raise HTTPException(status_code=404, detail="Prescription not found")
    return {"status": "success"}


@router.get("/patient/{patient_id}/doctor-questions")
def doctor_questions(patient_id: str):
    """Questions for the next visit, each with the chain of facts behind it, plus what is taken and what was reported."""
    return get_trail().questions(_patient(patient_id))


@router.put("/patient/{patient_id}/doctor-questions/{question_id}")
def set_question(patient_id: str, question_id: str, change: QuestionState):
    """Hide a question, or mark it answered with a note. If the facts behind it change, it comes back as a new question."""
    trail, patient = get_trail(), _patient(patient_id)
    trail.set_question(patient, question_id, change.state, change.note, change.logged_by)
    return trail.questions(patient)
