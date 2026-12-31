"""
CRUD endpoints for patient data (medications, conditions).
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional, List
from datetime import datetime, timezone

router = APIRouter()

# ==================== REQUEST MODELS ====================

class MedicationCreate(BaseModel):
    """Model for creating a new medication."""
    name: str
    dosage: str
    frequency: str
    purpose: str
    start_date: Optional[str] = None
    generic_name: Optional[str] = None
    route: Optional[str] = "oral"
    time_schedule: List[str] = []
    prescribing_doctor: Optional[str] = None

class MedicationUpdate(BaseModel):
    """Model for updating a medication."""
    name: Optional[str] = None
    dosage: Optional[str] = None
    frequency: Optional[str] = None
    purpose: Optional[str] = None
    active: Optional[bool] = None

class ConditionCreate(BaseModel):
    """Model for adding a new condition."""
    name: str
    diagnosed_date: Optional[str] = None
    severity: Optional[str] = "moderate"
    status: Optional[str] = "active"


# ==================== MEDICATION ENDPOINTS ====================

@router.post("/patient/{patient_id}/medications")
def add_medication(patient_id: str, medication: MedicationCreate):
    """Add a new medication for a patient.
    
    Args:
        patient_id: Patient identifier
        medication: Medication details
        
    Returns:
        Created medication
    """
    from backend.services.neo4j_service import get_neo4j_service
    neo4j_service = get_neo4j_service()
    
    # Prepare medication data
    med_data = {
        "name": medication.name,
        "dosage": medication.dosage,
        "frequency": medication.frequency,
        "purpose": medication.purpose,
        "start_date": medication.start_date or datetime.now(timezone.utc).isoformat(),
        "generic_name": medication.generic_name,
        "route": medication.route,
        "time_schedule": medication.time_schedule,
        "prescribing_doctor": medication.prescribing_doctor,
    }
    
    # Add to graph
    result = neo4j_service.add_medication(patient_id, med_data)
    
    if result:
        return {"status": "success", "medication": result}
    else:
        raise HTTPException(status_code=500, detail="Failed to add medication")


@router.put("/patient/{patient_id}/medications/{medication_name}")
def update_medication(patient_id: str, medication_name: str, updates: MedicationUpdate):
    """Update an existing medication."""
    from backend.services.neo4j_service import get_neo4j_service
    neo4j_service = get_neo4j_service()
    
    update_data = {k: v for k, v in updates.model_dump().items() if v is not None}
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")
    
    result = neo4j_service.update_medication(patient_id, medication_name, update_data)
    
    if result:
        return {"status": "success", "medication": result}
    else:
        raise HTTPException(status_code=404, detail="Medication not found")


@router.delete("/patient/{patient_id}/medications/{medication_name}")
def delete_medication(patient_id: str, medication_name: str):
    """Delete a medication (marks as inactive)."""
    from backend.services.neo4j_service import get_neo4j_service
    neo4j_service = get_neo4j_service()
    
    result = neo4j_service.delete_medication(patient_id, medication_name)
    
    if result:
        return {"status": "success", "message": f"Medication '{medication_name}' removed"}
    else:
        raise HTTPException(status_code=404, detail="Medication not found")


# ==================== CONDITION ENDPOINTS ====================

@router.post("/patient/{patient_id}/conditions")
def add_condition(patient_id: str, condition: ConditionCreate):
    """Add a new medical condition for a patient."""
    from backend.services.neo4j_service import get_neo4j_service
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
    from backend.services.neo4j_service import get_neo4j_service
    neo4j_service = get_neo4j_service()
    
    result = neo4j_service.delete_condition(patient_id, condition_name)
    
    if result:
        return {"status": "success", "message": f"Condition '{condition_name}' removed"}
    else:
        raise HTTPException(status_code=404, detail="Condition not found")
