"""
Symptom data models for Family Health Guardian.
Defines Pydantic models for Symptom entities.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import Optional, Dict, Any


class Symptom(BaseModel):
    """Symptom tracking model."""
    
    name: str = Field(..., description="Symptom name (e.g., 'headache', 'dizziness', 'nausea')")
    severity: str = Field(..., description="Severity level: 'mild', 'moderate', 'severe', 'critical'")
    timestamp: datetime = Field(default_factory=datetime.now, description="When symptom occurred")
    duration: Optional[str] = Field(None, description="How long symptom lasted (e.g., '2 hours', '30 minutes')")
    description: Optional[str] = Field(None, description="Detailed description of the symptom")
    context: Optional[str] = Field(None, description="Context (e.g., 'after taking medication', 'after eating')")
    related_medication: Optional[str] = Field(None, description="Medication name if symptom is related")
    patient_id: str = Field(..., description="Patient ID")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "dizziness",
                "severity": "moderate",
                "timestamp": "2025-01-24T09:30:00",
                "duration": "2 hours",
                "description": "Feeling lightheaded and unsteady",
                "context": "after taking morning medication",
                "related_medication": "Lisinopril",
                "patient_id": "PAT001"
            }
        }


class SymptomCreate(BaseModel):
    """Model for creating/logging a new symptom."""
    
    patient_id: str = Field(..., description="Patient ID")
    name: str = Field(..., description="Symptom name")
    severity: str = Field(default="moderate", description="Severity: mild, moderate, severe, critical")
    duration: Optional[str] = None
    description: Optional[str] = None
    context: Optional[str] = None
    related_medication: Optional[str] = None
    logged_by: Optional[str] = None
    timestamp: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "name": "headache",
                "severity": "mild",
                "description": "Mild headache on left side"
            }
        }


class SymptomQuery(BaseModel):
    """Model for querying symptoms with filters."""
    
    patient_id: str
    start_date: Optional[datetime] = None
    end_date: Optional[datetime] = None
    symptom_name: Optional[str] = None
    severity: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "start_date": "2025-01-01T00:00:00",
                "end_date": "2025-01-31T23:59:59",
                "severity": "moderate"
            }
        }


class SymptomAnalysis(BaseModel):
    """Model for symptom analysis results."""
    
    patient_id: str
    total_symptoms: int
    most_common_symptom: Optional[str] = None
    average_severity: Optional[str] = None
    potential_side_effects: list[Dict[str, Any]] = Field(default_factory=list)
    patterns: list[str] = Field(default_factory=list)
    
    class Config:
        json_schema_extra = {
            "example": {
                "patient_id": "PAT001",
                "total_symptoms": 15,
                "most_common_symptom": "dizziness",
                "average_severity": "moderate",
                "potential_side_effects": [
                    {
                        "medication": "Lisinopril",
                        "symptom": "dizziness",
                        "frequency": 5
                    }
                ],
                "patterns": ["Dizziness occurs within 2 hours of taking Lisinopril"]
            }
        }
