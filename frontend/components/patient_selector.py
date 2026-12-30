"""
Patient selector component for sidebar.
Allows switching between different patient profiles.
"""

import streamlit as st
from frontend.utils.session_manager import SessionManager


def render_patient_selector():
    """Render patient selector dropdown in sidebar."""
    
    st.sidebar.markdown("---")
    st.sidebar.subheader("👤 Patient Profile")
    
    # Get available patients
    available_patients = st.session_state.get('available_patients', [])
    current_patient_id = SessionManager.get_patient_id()
    
    # Create display options
    patient_options = {f"{p['name']} ({p['id']})": p['id'] for p in available_patients}
    
    # Find current selection
    current_label = None
    for label, pid in patient_options.items():
        if pid == current_patient_id:
            current_label = label
            break
    
    if not current_label and patient_options:
        current_label = list(patient_options.keys())[0]
    
    # Selector
    selected_label = st.sidebar.selectbox(
        "Select Patient",
        list(patient_options.keys()),
        index=list(patient_options.keys()).index(current_label) if current_label else 0,
        key="patient_selector"
    )
    
    # Update if an existing patient is changed
    selected_id = patient_options[selected_label]
    if selected_id != current_patient_id:
        SessionManager.set_patient_id(selected_id)
        st.rerun()
    
    # Show current patient info
    patient_name = selected_label.split('(')[0].strip()
    st.sidebar.info(f"📋 Viewing: **{patient_name}**")
    
    st.sidebar.markdown("---")
