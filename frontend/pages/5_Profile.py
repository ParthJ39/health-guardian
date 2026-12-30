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
from frontend.utils.config import API_BASE_URL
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
                    if condition.get('notes'):
                        st.write(f"**Notes:** {condition.get('notes')}")
                    if 'diagnosed_date' in condition:
                        st.write(f"**Diagnosed:** {str(condition.get('diagnosed_date'))[:10]}")
                
                with col_b:
                    if 'severity' in condition:
                        st.write(f"**Severity:** {condition.get('severity', 'N/A')}")
                
                with col_c:
                    if st.button("🗑️", key=f"del_cond_{i}", help="Delete condition"):
                        try:
                            response = requests.delete(
                                f"{API_BASE_URL}/api/patient/{patient_id}/conditions/{condition.get('name')}",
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
            cond_name = st.text_input("Condition Name*", help="The formal medical name of the disease or diagnosis (e.g., Hypertension, Type 2 Diabetes)")
            col_sev, col_date = st.columns(2)
            with col_sev:
                cond_severity = st.selectbox("Severity", ["mild", "moderate", "severe"], help="How much does this currently impact your daily life?")
            with col_date:
                cond_date = st.date_input("Diagnosed Date", help="When did a doctor officially diagnose this?")
                
            cond_notes = st.text_area("Clinical Notes (Optional)", help="Any extra details, triggers, or specific symptoms associated with this condition?")
            
            submitted = st.form_submit_button("Add Condition")
            
            if submitted:
                if not cond_name:
                    st.error("Condition name is required")
                else:
                    try:
                        # Convert Date to ISO string expected by Pydantic datetime
                        dt_iso = datetime.combine(cond_date, datetime.min.time()).isoformat()
                        
                        response = requests.post(
                            f"{API_BASE_URL}/api/patient/{patient_id}/conditions",
                            json={
                                "name": cond_name,
                                "severity": cond_severity,
                                "diagnosed_date": dt_iso,
                                "notes": cond_notes,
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
                    st.write(f"**Generic Name:** {med.get('generic_name', 'N/A')}")
                    st.write(f"**Dosage:** {med.get('dosage', 'N/A')}")
                    st.write(f"**Route:** {med.get('route', 'oral')}")
                    st.write(f"**Frequency:** {med.get('frequency', 'N/A')}")
                    if med.get('time_schedule'):
                        st.write(f"**Schedule:** {', '.join(med.get('time_schedule', []))}")
                
                with col2:
                    st.write(f"**Purpose:** {med.get('purpose', 'N/A')}")
                    if 'start_date' in med:
                        st.write(f"**Started:** {str(med.get('start_date'))[:10]}")
                    if med.get('prescribing_doctor'):
                        st.write(f"**Doctor:** {med.get('prescribing_doctor')}")
                    if med.get('side_effects'):
                        st.write(f"**Known Side Effects:** {', '.join(med.get('side_effects', []))}")
                    if med.get('pharmacy_notes'):
                        st.write(f"**Notes:** {med.get('pharmacy_notes')}")
                
                with col3:
                    if st.button("Delete", key=f"del_med_{i}", type="primary"):
                        try:
                            response = requests.delete(
                                f"{API_BASE_URL}/api/patient/{patient_id}/medications/{med.get('name')}",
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
            st.subheader("Medication Details")
            col_name, col_gen = st.columns(2)
            with col_name:
                med_name = st.text_input("Brand Name*", help="The commercial name on the bottle (e.g., Tylenol, Lipitor)")
            with col_gen:
                generic_name = st.text_input("Generic Name*", help="The active chemical ingredient (e.g., Acetaminophen, Atorvastatin)")
                
            col_dos, col_freq = st.columns(2)
            with col_dos:
                dosage = st.text_input("Dosage*", help="The strength of the pill (e.g., 10mg, 500mg)")
            with col_freq:
                frequency = st.selectbox("Frequency*", [
                    "Once daily", "Twice daily", "Three times daily", 
                    "As needed", "Every other day", "Weekly"
                ], help="How often this medication should be taken")
                
            col_route, col_time = st.columns(2)
            with col_route:
                route = st.selectbox("Route", ["oral", "topical", "injection", "inhaled", "sublingual", "other"], help="How the medication enters the body (e.g., oral = swallowed pill)")
            with col_time:
                time_schedule_str = st.text_input("Time Schedule", help="Comma separated times (e.g. 08:00, 20:00)")
                
            purpose = st.text_input("Purpose / Treatment For*", help="What medical condition does this medication treat?")
            
            col_start, col_doc = st.columns(2)
            with col_start:
                start_date = st.date_input("Start Date", help="When did you start taking this medication?")
            with col_doc:
                prescribing_doctor = st.text_input("Prescribing Doctor (Optional)", help="Which doctor prescribed this to you?")
                
            side_effects_str = st.text_input("Known Side Effects (Optional)", help="Comma separated signs to watch out for (e.g. Nausea, Dizziness)")
            pharmacy_notes = st.text_area("Pharmacy/Special Instructions (Optional)", help="Any special rules? (e.g., Take with food, Do not crush)")
            
            submitted = st.form_submit_button("Add Medication")
            
            if submitted:
                if not med_name or not generic_name or not dosage or not purpose:
                    st.error("Please fill in all required fields marked with *")
                else:
                    try:
                        # Clean up comma separated list inputs
                        time_arr = [t.strip() for t in time_schedule_str.split(',')] if time_schedule_str else []
                        se_arr = [s.strip() for s in side_effects_str.split(',')] if side_effects_str else []
                        dt_iso = datetime.combine(start_date, datetime.min.time()).isoformat()
                        
                        payload = {
                            "name": med_name,
                            "generic_name": generic_name,
                            "dosage": dosage,
                            "frequency": frequency,
                            "route": route,
                            "time_schedule": time_arr,
                            "start_date": dt_iso,
                            "purpose": purpose,
                            "side_effects": se_arr,
                            "prescribing_doctor": prescribing_doctor,
                            "pharmacy_notes": pharmacy_notes
                        }
                        
                        response = requests.post(
                            f"{API_BASE_URL}/api/patient/{patient_id}/medications",
                            json=payload,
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
