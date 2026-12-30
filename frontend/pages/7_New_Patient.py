"""
New Patient Page - Add a completely new profile to the Knowledge Graph
"""

import streamlit as st
import sys
from pathlib import Path
from datetime import datetime

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="New Patient", page_icon="➕", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()

st.title("➕ Onboard New Patient")
st.markdown("Create a new patient profile and optionally log their initial conditions or medications into the Knowledge Graph.")
st.markdown("---")

# Use a multistep flow with st.session_state
if "new_patient_step" not in st.session_state:
    st.session_state.new_patient_step = 1

if "draft_patient_id" not in st.session_state:
    st.session_state.draft_patient_id = None

# Step 1: Basic Information (Required)
if st.session_state.new_patient_step == 1:
    st.subheader("Step 1: Patient Basics")
    
    with st.form("basic_info_form"):
        col1, col2 = st.columns(2)
        with col1:
            patient_id = st.text_input("Patient ID (e.g., PAT003)", placeholder="PAT003")
            full_name = st.text_input("Full Name", placeholder="John Doe")
            
        with col2:
            age = st.number_input("Age", min_value=1, max_value=120, value=45)
            gender = st.selectbox("Gender", ["Male", "Female", "Other"])
            
        submit_basic = st.form_submit_button("Create Profile ->")
        
        if submit_basic:
            if not patient_id or not full_name:
                st.error("Patient ID and Full Name are required.")
            elif any(p['id'].lower() == patient_id.strip().lower() for p in st.session_state.available_patients):
                st.error(f"Patient ID '{patient_id.strip()}' already exists. Please enter a unique ID.")
            else:
                # API Call to Create
                patient_payload = {
                    "id": patient_id.strip(),
                    "name": full_name.strip(),
                    "age": age,
                    "gender": gender,
                    "conditions": []
                }
                
                res = api_client.create_patient(patient_payload)
                if res:
                    st.toast("Profile created successfully in Neo4j!", icon="✅")
                    # Update local state
                    st.session_state.draft_patient_id = patient_id.strip()
                    new_entry = {"id": patient_id.strip(), "name": full_name.strip()}
                    
                    # Prevent dupes in available patients
                    if not any(p['id'] == new_entry['id'] for p in st.session_state.available_patients):
                        st.session_state.available_patients.append(new_entry)
                    
                    SessionManager.set_patient_id(new_entry['id'])
                    # Move to Step 2
                    st.session_state.new_patient_step = 2
                    st.rerun()
                else:
                    st.error("Failed to create patient profile.")

# Step 2: Medications & Symptoms (Optional)
elif st.session_state.new_patient_step == 2:
    st.subheader(f"Step 2: Initialize Graph for {st.session_state.draft_patient_id}")
    st.info("You can add current medications or historical symptoms now, or skip this and use the Daily Log later.")
    
    col1, col2 = st.columns(2)
    
    with col1:
        st.write("#### Add Medication")
        with st.form("medication_form", clear_on_submit=True):
            med_name = st.text_input("Medication Name", placeholder="e.g., Lisinopril")
            med_generic = st.text_input("Generic Name", placeholder="e.g., Lisinopril")
            med_dose = st.text_input("Dosage", placeholder="e.g., 10mg")
            med_freq = st.selectbox("Frequency", ["Once daily", "Twice daily", "As needed"])
            med_purpose = st.text_input("Purpose", placeholder="e.g., Blood Pressure")
            
            add_med = st.form_submit_button("Add Medication")
            
            if add_med and med_name and med_dose:
                payload = {
                    "name": med_name,
                    "generic_name": med_generic or med_name,
                    "dosage": med_dose,
                    "frequency": med_freq,
                    "purpose": med_purpose or "General",
                    "route": "oral",
                    "time_schedule": ["08:00"] if "daily" in med_freq.lower() else [],
                    "start_date": datetime.now().isoformat()
                }
                if api_client.add_medication(st.session_state.draft_patient_id, payload):
                    st.success(f"Added {med_name}!")
                else:
                    st.error("Failed to add medication.")
                    
    with col2:
        st.write("#### Add Initial Symptom")
        with st.form("symptom_form", clear_on_submit=True):
            symp_name = st.text_input("Symptom", placeholder="e.g., Dizziness")
            symp_severity = st.selectbox("Severity", ["mild", "moderate", "severe"])
            symp_desc = st.text_area("Description")
            
            add_symp = st.form_submit_button("Add Symptom")
            
            if add_symp and symp_name:
                payload = {
                    "name": symp_name,
                    "severity": symp_severity,
                    "description": symp_desc,
                    "timestamp": datetime.now().isoformat()
                }
                if api_client.log_symptom(st.session_state.draft_patient_id, payload):
                    st.success(f"Added {symp_name}!")
                else:
                    st.error("Failed to add symptom.")
                    
    st.markdown("---")
    if st.button("Finish Onboarding & View Dashboard", type="primary", use_container_width=True):
        st.session_state.new_patient_step = 1 # reset for next time
        st.switch_page("pages/1_Dashboard.py")
