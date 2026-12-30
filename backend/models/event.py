"""
Event data models for Family Health Guardian.
Defines Pydantic models for health-related events.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, Dict, Any


class Event(BaseModel):
    """Health event model for tracking various patient events."""
    
    id: Optional[str] = Field(None, description="Unique event identifier")
    patient_id: str = Field(..., description="Patient ID")
    event_type: str = Field(..., description="Type: 'medication_taken', 'medication_missed', 'doctor_visit', 'symptom', 'measurement', 'note'")
    timestamp: datetime = Field(default_factory=datetime.now, description="When event occurred")
    description: str = Field(..., description="Event description")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional event data")
    alert_level: str = Field(default="low", description="Alert level: 'low', 'medium', 'high', 'critical'")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "EVT001",
                "patient_id": "PAT001",
                "event_type": "medication_missed",
                "timestamp": "2025-01-24T08:00:00",
                "description": "Missed Metformin dose at 8:00 AM",
                "metadata": {
                    "medication_name": "Metformin",
                    "scheduled_time": "08:00",
                    "reason": "Forgot"
                },
                "alert_level": "medium"
            }
        }


class MedicationEvent(BaseModel):
    """Specific event model for medication tracking."""
    
    patient_id: str
    medication_name: str
    event_type: str = Field(..., description="'taken', 'missed', 'skipped'")
    scheduled_time: datetime
    actual_time: Optional[datetime] = None
    reason: Optional[str] = Field(None, description="Reason for missed/skipped")
    notes: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "medication_name": "Lisinopril",
                "event_type": "taken",
                "scheduled_time": "2025-01-24T08:00:00",
                "actual_time": "2025-01-24T08:05:00",
                "notes": "Took with breakfast"
            }
        }


class DoctorVisitEvent(BaseModel):
    """Model for doctor visit events."""
    
    patient_id: str
    visit_date: datetime
    doctor_name: str
    visit_type: str = Field(..., description="'routine', 'follow-up', 'emergency', 'specialist'")
    notes: str = Field(..., description="Visit notes and outcomes")
    measurements: Dict[str, Any] = Field(default_factory=dict, description="Vitals and measurements")
    prescriptions_changed: bool = Field(default=False)
    next_appointment: Optional[datetime] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "visit_date": "2025-01-15T10:00:00",
                "doctor_name": "Dr. Smith",
                "visit_type": "routine",
                "notes": "Routine checkup - BP 138/85, A1C 6.8%. Continue current medications.",
                "measurements": {
                    "blood_pressure": "138/85",
                    "a1c": "6.8",
                    "weight": "180 lbs"
                },
                "prescriptions_changed": False,
                "next_appointment": "2025-04-15T10:00:00"
            }
        }


class MeasurementEvent(BaseModel):
    """Model for health measurements."""
    
    patient_id: str
    measurement_type: str = Field(..., description="'blood_pressure', 'blood_sugar', 'weight', 'temperature', 'heart_rate'")
    value: str = Field(..., description="Measurement value")
    unit: str = Field(..., description="Unit of measurement")
    timestamp: datetime = Field(default_factory=datetime.now)
    notes: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "measurement_type": "blood_pressure",
                "value": "135/82",
                "unit": "mmHg",
                "timestamp": "2025-01-24T08:30:00",
                "notes": "Measured after morning medication"
            }
        }


class EventCreate(BaseModel):
    """Generic model for creating events."""
    
    patient_id: str
    event_type: str
    description: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    alert_level: str = Field(default="low")
    logged_by: Optional[str] = None
    timestamp: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "event_type": "note",
                "description": "Feeling better today",
                "alert_level": "low"
            }
        }
