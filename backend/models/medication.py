"""
Medication data models for Family Health Guardian.
Defines Pydantic models for Medication entities.
"""

from pydantic import BaseModel, Field
from datetime import datetime, time
from typing import List, Optional


class Medication(BaseModel):
    """Medication model."""
    
    name: str = Field(..., description="Brand or generic medication name")
    generic_name: str = Field(..., description="Generic medication name")
    dosage: str = Field(..., description="Dosage amount (e.g., '10mg', '500mg')")
    frequency: str = Field(..., description="How often to take (e.g., 'Once daily', 'Twice daily')")
    route: str = Field(default="oral", description="Route of administration")
    time_schedule: List[str] = Field(default_factory=list, description="Times to take medication (e.g., ['08:00', '20:00'])")
    start_date: datetime = Field(..., description="When medication started")
    end_date: Optional[datetime] = Field(None, description="When medication ended (if applicable)")
    purpose: str = Field(..., description="What the medication treats")
    side_effects: List[str] = Field(default_factory=list, description="Known side effects")
    prescribing_doctor: Optional[str] = Field(None, description="Doctor who prescribed")
    pharmacy_notes: Optional[str] = Field(None, description="Special instructions")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Lisinopril",
                "generic_name": "Lisinopril",
                "dosage": "10mg",
                "frequency": "Once daily",
                "route": "oral",
                "time_schedule": ["08:00"],
                "start_date": "2020-03-15T00:00:00",
                "purpose": "Blood pressure control",
                "side_effects": ["Dizziness", "Dry cough", "Fatigue"],
                "prescribing_doctor": "Dr. Smith"
            }
        }


class MedicationAdherence(BaseModel):
    """Medication adherence tracking model."""
    
    medication_name: str = Field(..., description="Name of medication")
    scheduled_time: datetime = Field(..., description="When medication should be taken")
    taken_time: Optional[datetime] = Field(None, description="When medication was actually taken")
    status: str = Field(..., description="Status: 'taken', 'missed', 'skipped', 'delayed'")
    notes: Optional[str] = Field(None, description="Notes about this dose")
    
    class Config:
        json_schema_extra = {
            "example": {
                "medication_name": "Lisinopril",
                "scheduled_time": "2025-01-24T08:00:00",
                "taken_time": "2025-01-24T08:15:00",
                "status": "delayed",
                "notes": "Took 15 minutes late"
            }
        }


class MedicationCreate(BaseModel):
    """Model for adding new medication."""
    
    patient_id: str = Field(..., description="Patient ID")
    name: str
    generic_name: str
    dosage: str
    frequency: str
    route: str = "oral"
    time_schedule: List[str] = Field(default_factory=list)
    start_date: datetime
    purpose: str
    prescribing_doctor: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "name": "Metformin",
                "generic_name": "Metformin HCL",
                "dosage": "500mg",
                "frequency": "Twice daily",
                "time_schedule": ["08:00", "20:00"],
                "start_date": "2025-01-24T00:00:00",
                "purpose": "Blood sugar control"
            }
        }
