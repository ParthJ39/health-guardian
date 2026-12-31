"""
Patient data models for Family Health Guardian.
Defines Pydantic models for Patient and Condition entities.
"""

import re

from pydantic import BaseModel, Field, field_validator
from datetime import datetime
from typing import List, Optional


class Condition(BaseModel):
    """Medical condition model."""
    
    name: str = Field(..., description="Condition name (e.g., 'Hypertension')")
    diagnosed_date: datetime = Field(..., description="Date of diagnosis")
    severity: str = Field(default="moderate", description="Severity level: mild, moderate, severe")
    notes: Optional[str] = Field(None, description="Additional notes about the condition")
    
    class Config:
        json_schema_extra = {
            "example": {
                "name": "Hypertension",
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
    care_circle: List[str] = Field(default_factory=list, description="Family members and carers who log for this patient")
    timezone: Optional[str] = Field(None, description="Where the patient lives, e.g. 'Asia/Kolkata'")
    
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
    care_circle: Optional[List[str]] = None
    timezone: Optional[str] = None
    usual_times: Optional[List[str]] = Field(None, min_length=4, max_length=4, description="Morning, afternoon, evening and night",
                                             examples=[["08:00", "14:00", "20:00", "22:00"]])

    @field_validator("usual_times")
    @classmethod
    def _real_times(cls, value):
        if value and not all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) for t in value):
            raise ValueError("Times look like 08:00")
        return value
    
    class Config:
        json_schema_extra = {
            "example": {
                "emergency_contact": "+1-555-9999"
            }
        }
