"""
Profile Page - Patient Information Management with CRUD
View and edit patient profile, conditions, and medications.
"""

import streamlit as st
import requests
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Profile", page_icon="👤", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()
patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Patient Profile")
st.markdown("View and manage your health profile")
st.markdown("---")

# Get patient data
patient_data = api_client.get_patient(patient_id)
medications = api_client.get_medications(patient_id)

if not patient_data:
    st.error("Could not load patient data")
    st.stop()

# Tabs
tab1, tab2, tab3 = st.tabs(["Personal Info", "Conditions", "Medications"])

with tab1:
    st.subheader("Personal Information")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.text_input("Patient ID", value=patient_data.get('id', 'N/A'), disabled=True)
        st.text_input("Name", value=patient_data.get('name', ''))
        st.number_input("Age", value=patient_data.get('age', 0), min_value=0, max_value=150)
    
    with col2:
        st.selectbox("Gender", options=["Male", "Female", "Other"], 
                    index=0 if patient_data.get('gender') == 'Male' else 1)
        st.text_input("Emergency Contact", value=patient_data.get('emergency_contact', ''))
    
    if st.button("💾 Save Changes"):
        st.info("ℹ️ Personal info editing will be added in future updates")

with tab2:
    st.subheader("Medical Conditions")
    
    conditions = patient_data.get('conditions', [])
    
    if conditions:
        for i, condition in enumerate(conditions):
            with st.expander(f"{condition.get('name', 'Unknown')}", expanded=False):
                col_a, col_b, col_c = st.columns([3, 3, 1])
                
                with col_a:
                    st.write(f"**Description:** {condition.get('description', 'N/A')}")
                    if 'diagnosed_date' in condition:
                        st.write(f"**Diagnosed:** {condition.get('diagnosed_date', 'N/A')}")
                
                with col_b:
                    if 'severity' in condition:
                        st.write(f"**Severity:** {condition.get('severity', 'N/A')}")
                    if 'icd10_code' in condition:
                        st.write(f"**ICD-10:** {condition.get('icd10_code', 'N/A')}")
                
                with col_c:
                    if st.button("🗑️", key=f"del_cond_{i}", help="Delete condition"):
                        try:
                            response = requests.delete(
                                f"http://localhost:8000/api/patient/{patient_id}/conditions/{condition.get('name')}",
                                timeout=5
                            )
                            if response.status_code == 200:
                                st.success("Condition removed!")
                                st.rerun()
                            else:
                                st.error("Failed to remove condition")
                        except Exception as e:
                            st.error(f"Error: {str(e)}")
    else:
        st.info("No conditions on record")
    
    st.markdown("---")
    
    # Add condition form
    with st.expander("Add New Condition", expanded=False):
        with st.form("add_condition_form"):
            cond_name = st.text_input("Condition Name*")
            cond_severity = st.selectbox("Severity", ["mild", "moderate", "severe"])
            
            submitted = st.form_submit_button("Add Condition")
            
            if submitted:
                if not cond_name:
                    st.error("Condition name is required")
                else:
                    try:
                        response = requests.post(
                            f"http://localhost:8000/api/patient/{patient_id}/conditions",
                            json={
                                "name": cond_name,
                                "severity": cond_severity,
                                "status": "active"
                            },
                            timeout=5
                        )
                        
                        if response.status_code == 200:
                            st.success(f"✅ Added condition: {cond_name}")
                            st.rerun()
                        else:
                            st.error(f"Failed to add condition: {response.status_code}")
                    except Exception as e:
                        st.error(f"Error: {str(e)}")

with tab3:
    st.subheader("Medications")
    
    if medications:
        for i, med in enumerate(medications):
            with st.expander(f"{med.get('name', 'Unknown')}", expanded=False):
                col1, col2, col3 = st.columns([3, 3, 1])
                
                with col1:
                    st.write(f"**Dosage:** {med.get('dosage', 'N/A')}")
                    st.write(f"**Frequency:** {med.get('frequency', 'N/A')}")
                
                with col2:
                    st.write(f"**Purpose:** {med.get('purpose', 'N/A')}")
                    if 'start_date' in med:
                        st.caption(f"Started: {str(med.get('start_date'))[:10]}")
                
                with col3:
                    if st.button("Delete", key=f"del_med_{i}", type="primary"):
                        try:
                            response = requests.delete(
                                f"http://localhost:8000/api/patient/{patient_id}/medications/{med.get('name')}",
                                timeout=5
                            )
                            if response.status_code == 200:
                                st.success("Removed!")
                                st.rerun()
                            else:
                                st.error("Failed")
                        except Exception as e:
                            st.error(f"Error: {str(e)}")
    else:
        st.info("No medications on record")
    
    st.markdown("---")
    
    # Add medication form
    with st.expander("Add New Medication", expanded=False):
        with st.form("add_medication_form"):
            med_name = st.text_input("Medication Name*")
            col_a, col_b = st.columns(2)
            
            with col_a:
                dosage = st.text_input("Dosage (e.g., 10mg)")
                frequency = st.selectbox("Frequency", [
                    "Once daily",
                    "Twice daily",
                    "Three times daily",
                    "As needed",
                    "Every other day",
                    "Weekly"
                ])
            
            with col_b:
                purpose = st.text_input("Purpose")
            
            submitted = st.form_submit_button("Add Medication")
            
            if submitted:
                if not med_name or not dosage:
                    st.error("Medication name and dosage are required")
                else:
                    try:
                        response = requests.post(
                            f"http://localhost:8000/api/patient/{patient_id}/medications",
                            json={
                                "name": med_name,
                                "dosage": dosage,
                                "frequency": frequency,
                                "purpose": purpose
                            },
                            timeout=5
                        )
                        
                        if response.status_code == 200:
                            st.success(f"✅ Added medication: {med_name}")
                            st.rerun()
                        else:
                            st.error(f"Failed to add medication: {response.status_code}")
                    except Exception as e:
                        st.error(f"Error: {str(e)}")

# Sidebar - Quick stats
with st.sidebar:
    st.header("Profile Summary")
    
    st.metric("Conditions", len(patient_data.get('conditions', [])))
    st.metric("Medications", len(medications))
    
    st.markdown("---")
    
    if st.button("Refresh Profile"):
        SessionManager.clear_cache()
        st.rerun()

# Footer
st.markdown("---")
st.caption(f"Profile for patient {patient_id}")
