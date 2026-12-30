"""
API client for communicating with the FastAPI backend.
Handles all HTTP requests and WebSocket connections.
"""

import requests
import json
from typing import Dict, Any, Optional, List
import streamlit as st

from frontend.utils.config import API_BASE_URL


class APIClient:
    """Client for interacting with Family Health Guardian API."""
    
    def __init__(self, base_url: str = API_BASE_URL):
        """Initialize API client.
        
        Args:
            base_url: Base URL of the FastAPI backend
        """
        self.base_url = base_url
        self.session = requests.Session()
    
    # ==================== PATIENT ENDPOINTS ====================
    
    def get_all_patients(self) -> List[Dict[str, Any]]:
        """Get all available patients.
        
        Returns:
            List of patient dictionaries
        """
        try:
            response = self.session.get(f"{self.base_url}/api/patients")
            response.raise_for_status()
            data = response.json()
            return data.get("patients", [])
        except Exception as e:
            st.error(f"Error fetching all patients: {e}")
            return []
    
    def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        """Get patient information.
        
        Args:
            patient_id: Patient identifier
            
        Returns:
            Patient data dictionary or None if error
        """
        try:
            response = self.session.get(f"{self.base_url}/api/patient/{patient_id}")
            response.raise_for_status()
            return response.json()
        except Exception as e:
            st.error(f"Error fetching patient: {e}")
            return None
    
    def update_patient(self, patient_id: str, data: Dict[str, Any]) -> bool:
        """Update patient information.
        
        Args:
            patient_id: Patient identifier
            data: Updated patient data
            
        Returns:
            True if successful, False otherwise
        """
        try:
            response = self.session.put(
                f"{self.base_url}/api/patient/{patient_id}",
                json=data
            )
            response.raise_for_status()
            return True
        except Exception as e:
            st.error(f"Error updating patient: {e}")
            return False
            
    def create_patient(self, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Create a new patient in Neo4j.
        
        Args:
            data: New patient data dictionary (requires at minimum 'id' and 'name')
            
        Returns:
            Created patient data dictionary or None if error
        """
        try:
            response = self.session.post(
                f"{self.base_url}/api/patient",
                json=data
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            st.error(f"Error creating patient: {e}")
            return None
    
    # ==================== MEDICATION ENDPOINTS ====================
    
    def get_medications(self, patient_id: str) -> List[Dict[str, Any]]:
        """Get patient's medications.
        
        Args:
            patient_id: Patient identifier
            
        Returns:
            List of medications
        """
        try:
            response = self.session.get(
                f"{self.base_url}/api/patient/{patient_id}/medications"
            )
            response.raise_for_status()
            data = response.json()
            return data.get('medications', [])
        except Exception as e:
            st.error(f"Error fetching medications: {e}")
            return []
    
    def get_side_effects(self, medication_name: str) -> List[str]:
        """Get known side effects for a medication.
        
        Args:
            medication_name: Medication name
            
        Returns:
            List of side effects
        """
        try:
            response = self.session.get(
                f"{self.base_url}/api/medication/{medication_name}/side-effects"
            )
            response.raise_for_status()
            data = response.json()
            return data.get('side_effects', [])
        except Exception as e:
            st.error(f"Error fetching side effects: {e}")
            return []
            
    def add_medication(self, patient_id: str, medication_data: Dict[str, Any]) -> bool:
        """Add a medication to patient taking relation.
        
        Args:
            patient_id: Patient ID
            medication_data: Payload for medication
            
        Returns:
            True if successful
        """
        try:
            medication_data['patient_id'] = patient_id
            response = self.session.post(
                f"{self.base_url}/api/patient/{patient_id}/medications",
                json=medication_data
            )
            response.raise_for_status()
            return True
        except Exception as e:
            st.error(f"Error adding medication: {e}")
            return False
    
    # ==================== SYMPTOM ENDPOINTS ====================
    
    def get_symptoms(
        self, 
        patient_id: str, 
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get patient symptoms.
        
        Args:
            patient_id: Patient identifier
            start_date: Start date (ISO format)
            end_date: End date (ISO format)
            
        Returns:
            List of symptoms
        """
        try:
            params = {}
            if start_date:
                params['start_date'] = start_date
            if end_date:
                params['end_date'] = end_date
            
            response = self.session.get(
                f"{self.base_url}/api/patient/{patient_id}/symptoms",
                params=params
            )
            response.raise_for_status()
            data = response.json()
            return data.get('symptoms', [])
        except Exception as e:
            st.error(f"Error fetching symptoms: {e}")
            return []
    
    def log_symptom(self, patient_id: str, symptom_data: Dict[str, Any]) -> bool:
        """Log a new symptom.
        
        Args:
            patient_id: Patient identifier
            symptom_data: Symptom information
            
        Returns:
            True if successful
        """
        try:
            symptom_data['patient_id'] = patient_id
            response = self.session.post(
                f"{self.base_url}/api/patient/{patient_id}/symptoms",
                json=symptom_data
            )
            response.raise_for_status()
            return True
        except Exception as e:
            st.error(f"Error logging symptom: {e}")
            return False
            
    def log_event(self, patient_id: str, event_data: Dict[str, Any]) -> bool:
        """Log a general health event.
        
        Args:
            patient_id: Patient identifier
            event_data: Event information
            
        Returns:
            True if successful
        """
        try:
            event_data['patient_id'] = patient_id
            response = self.session.post(
                f"{self.base_url}/api/patient/{patient_id}/events",
                json=event_data
            )
            response.raise_for_status()
            return True
        except Exception as e:
            st.error(f"Error logging event: {e}")
            return False
    
    # ==================== TIMELINE ENDPOINTS ====================
    
    def get_timeline(self, patient_id: str, days: int = 30) -> List[Dict[str, Any]]:
        """Get patient timeline.
        
        Args:
            patient_id: Patient identifier
            days: Number of days to look back
            
        Returns:
            Timeline events
        """
        try:
            response = self.session.get(
                f"{self.base_url}/api/patient/{patient_id}/timeline",
                params={'days': days}
            )
            response.raise_for_status()
            data = response.json()
            return data.get('timeline', [])
        except Exception as e:
            st.error(f"Error fetching timeline: {e}")
            return []
    
    # ==================== REPORT ENDPOINTS ====================
    
    def generate_report(
        self, 
        patient_id: str, 
        start_date: str, 
        end_date: str
    ) -> Optional[Dict[str, Any]]:
        """Generate patient report.
        
        Args:
            patient_id: Patient identifier
            start_date: Report start date
            end_date: Report end date
            
        Returns:
            Report data
        """
        try:
            response = self.session.post(
                f"{self.base_url}/api/report/generate",
                params={
                    'patient_id': patient_id,
                    'start_date': start_date,
                    'end_date': end_date
                }
            )
            response.raise_for_status()
            return response.json()
        except Exception as e:
            st.error(f"Error generating report: {e}")
            return None
    
    # ==================== HEALTH CHECK ====================
    
    def health_check(self) -> bool:
        """Check if backend is reachable.
        
        Returns:
            True if backend is healthy
        """
        try:
            response = self.session.get(f"{self.base_url}/health", timeout=2)
            response.raise_for_status()
            return True
        except:
            return False


# Global API client instance
@st.cache_resource
def get_api_client() -> APIClient:
    """Get or create the global API client instance.
    
    Returns:
        APIClient instance
    """
    return APIClient()
