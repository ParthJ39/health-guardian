"""
Patient data models for Family Health Guardian.
Defines Pydantic models for Patient and Condition entities.
"""

from pydantic import BaseModel, Field
from datetime import datetime
from typing import List, Optional


class Condition(BaseModel):
    """Medical condition model."""
    
    name: str = Field(..., description="Condition name (e.g., 'Hypertension')")
    icd10_code: str = Field(..., description="ICD-10 diagnosis code")
    diagnosed_date: datetime = Field(..., description="Date of diagnosis")
    severity: str = Field(default="moderate", description="Severity level: mild, moderate, severe")
    notes: Optional[str] = Field(None, description="Additional notes about the condition")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Hypertension",
                "icd10_code": "I10",
                "diagnosed_date": "2020-03-15T00:00:00",
                "severity": "moderate",
                "notes": "Controlled with medication"
            }
        }


class Patient(BaseModel):
    """Patient profile model."""
    
    id: str = Field(..., description="Unique patient identifier")
    name: str = Field(..., description="Patient full name")
    age: int = Field(..., ge=0, le=150, description="Patient age")
    gender: str = Field(..., description="Patient gender")
    conditions: List[Condition] = Field(default_factory=list, description="List of medical conditions")
    created_at: datetime = Field(default_factory=datetime.now, description="Profile creation timestamp")
    updated_at: Optional[datetime] = Field(None, description="Last update timestamp")
    emergency_contact: Optional[str] = Field(None, description="Emergency contact information")
    
    class Config:
        json_schema_extra = {
            "example": {
                "id": "PAT001",
                "name": "Robert Chen",
                "age": 68,
                "gender": "Male",
                "conditions": [
                    {
                        "name": "Hypertension",
                        "icd10_code": "I10",
                        "diagnosed_date": "2020-03-15T00:00:00",
                        "severity": "moderate"
                    }
                ],
                "emergency_contact": "+1-555-0123"
            }
        }


class PatientUpdate(BaseModel):
    """Model for updating patient information."""
    
    name: Optional[str] = None
    age: Optional[int] = Field(None, ge=0, le=150)
    gender: Optional[str] = None
    emergency_contact: Optional[str] = None
    
    class Config:
        json_schema_extra = {
            "example": {
                "emergency_contact": "+1-555-9999"
            }
        }
