"""
CRUD endpoints for patient data (medications, conditions).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import List, Literal, Optional
from datetime import datetime, timezone

from backend.core import doses as D
from backend.services.care import AlreadyListed, get_care
from backend.services.medicine_list import get_medicine_list
from backend.services.neo4j_service import get_neo4j_service

router = APIRouter()

# ==================== REQUEST MODELS ====================

class MedicationFields(BaseModel):
    """How one patient takes a medicine."""
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    purpose: Optional[str] = None
    prescribing_doctor: Optional[str] = None
    time_schedule: Optional[List[str]] = Field(None, description="Times on the patient's clock, e.g. ['08:00', '20:00']")
    repeat: Optional[Literal["daily", "weekdays", "as_needed"]] = None
    weekdays: Optional[List[int]] = Field(None, description="For repeat=weekdays. 0 is Monday, 6 is Sunday")
    end_date: Optional[str] = Field(None, description="Last day to take it, e.g. 2027-01-05. Empty text removes it")
    food: Optional[Literal["before", "after", "with", ""]] = None
    brand: Optional[str] = Field(None, description="The brand on the strip now, if the pharmacist swapped it")
    ingredient: Optional[str] = None
    strength: Optional[str] = None
    list_code: Optional[str] = Field(None, description="Code from the medicine list. Empty means typed in as written")
    logged_by: str = ""


class MedicationCreate(MedicationFields):
    name: str


class MedicationUpdate(MedicationFields):
    pass


class ConditionCreate(BaseModel):
    """Model for adding a new condition."""
    name: str
    diagnosed_date: Optional[str] = None
    severity: Optional[str] = "moderate"
    status: Optional[str] = "active"


# ==================== MEDICATION ENDPOINTS ====================

def _patient(patient_id: str) -> dict:
    patient = get_care().store.patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    return patient


@router.get("/patient/{patient_id}/medications")
def list_medications(patient_id: str):
    """What the patient takes, each with its schedule in words."""
    meds = get_care().store.medicines(patient_id)
    return {"patient_id": patient_id, "medications": [{**m, "label": D.label(m), "schedule_text": D.describe(m)} for m in meds]}


@router.post("/patient/{patient_id}/medications")
def add_medication(patient_id: str, medication: MedicationCreate):
    """Add a medicine. 409 if it is already on this patient's list."""
    data = medication.model_dump(exclude_none=True)
    by = data.pop("logged_by", "")
    try:
        return {"status": "success", "medication": get_care().add_medicine(_patient(patient_id), data, by)}
    except AlreadyListed as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.put("/patient/{patient_id}/medications/{medication_name}")
def update_medication(patient_id: str, medication_name: str, updates: MedicationUpdate):
    """Change a medicine for this patient only. A new schedule may wait for confirmation: see `confirm` and `pending`."""
    data = updates.model_dump(exclude_none=True)
    by = data.pop("logged_by", "")
    if not data:
        raise HTTPException(status_code=400, detail="No fields to update")
    try:
        result = get_care().change_medicine(_patient(patient_id), medication_name, data, by)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    if not result:
        raise HTTPException(status_code=404, detail="Medication not found")
    return {"status": "success", "medication": result}


@router.get("/medicine-list/search")
def search_medicine_list(q: str = "", limit: int = 12):
    """Find a medicine by a few letters. `available` is false until the list is imported (data/import_medicines.py)."""
    medicines = get_medicine_list()
    return {"available": medicines.available, "results": medicines.search(q, min(max(limit, 1), 50))}


@router.delete("/patient/{patient_id}/medications/{medication_name}")
def delete_medication(patient_id: str, medication_name: str):
    """Stop tracking a medicine. Past doses stay in the history."""
    patient = _patient(patient_id)
    result = get_neo4j_service().delete_medication(patient_id, medication_name)

    if result:
        get_care().sync_doses(patient)  # takes away the doses still to come
        return {"status": "success", "message": f"Medication '{medication_name}' removed"}
    else:
        raise HTTPException(status_code=404, detail="Medication not found")


# ==================== CONDITION ENDPOINTS ====================

@router.post("/patient/{patient_id}/conditions")
def add_condition(patient_id: str, condition: ConditionCreate):
    """Add a new medical condition for a patient."""
    neo4j_service = get_neo4j_service()
    
    cond_data = {
        "name": condition.name,
        "diagnosed_date": condition.diagnosed_date or datetime.now(timezone.utc).isoformat(),
        "severity": condition.severity,
        "status": condition.status
    }
    
    result = neo4j_service.add_condition(patient_id, cond_data)
    
    if result:
        return {"status": "success", "condition": result}
    else:
        raise HTTPException(status_code=500, detail="Failed to add condition")


@router.delete("/patient/{patient_id}/conditions/{condition_name}")
def delete_condition(patient_id: str, condition_name: str):
    """Delete a medical condition."""
    neo4j_service = get_neo4j_service()
    
    result = neo4j_service.delete_condition(patient_id, condition_name)
    
    if result:
        return {"status": "success", "message": f"Condition '{condition_name}' removed"}
    else:
        raise HTTPException(status_code=404, detail="Condition not found")
