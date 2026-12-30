"""
Reports Page - Generate Health Reports
Create downloadable health reports for doctor visits.
"""

import streamlit as st
import json
from datetime import datetime, timedelta
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.config import API_BASE_URL
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Reports", page_icon="📄", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()
patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Health Reports")
st.markdown("Generate comprehensive health reports for your doctor")
st.markdown("---")

# Report configuration
st.subheader("Report Configuration")

col1, col2 = st.columns(2)

with col1:
    start_date = st.date_input(
        "Start Date",
        value=datetime.now() - timedelta(days=30)
    )

with col2:
    end_date = st.date_input(
        "End Date",
        value=datetime.now()
    )

# Report options
st.subheader("Include in Report")

include_summary = st.checkbox("Patient Summary", value=True)
include_medications = st.checkbox("Medications List", value=True)
include_symptoms = st.checkbox("Symptom History", value=True)
include_timeline = st.checkbox("Timeline Events", value=True)
include_ai_insights = st.checkbox("AI-Generated Insights", value=True)

st.markdown("---")

# Generate button
if st.button("Generate Report", type="primary"):
    with st.spinner("Generating report..."):
        # Get report data
        report_data = api_client.generate_report(
            patient_id,
            start_date.isoformat(),
            end_date.isoformat()
        )
        
        if report_data:
            # Store in session state
            st.session_state.report_data = report_data
            st.session_state.report_dates = (start_date, end_date)
            st.success("Report generated successfully!")
        else:
            st.error("Failed to generate report")

# Display report if it exists in session
if 'report_data' in st.session_state and st.session_state.report_data:
    report_data = st.session_state.report_data
    start_date, end_date = st.session_state.report_dates
    
    # Display report preview
    st.subheader("Report Preview")
    
    # Patient info
    if include_summary:
        st.markdown("### Patient Summary")
        patient = report_data.get('patient', {})
        st.write(f"**Name:** {patient.get('name', 'N/A')}")
        st.write(f"**Age:** {patient.get('age', 'N/A')}")
        st.write(f"**Gender:** {patient.get('gender', 'N/A')}")
        st.write(f"**Report Period:** {start_date} to {end_date}")
        st.markdown("---")
    
    # Medications
    if include_medications:
        st.markdown("### Current Medications")
        medications = report_data.get('medications', [])
        if medications:
            for med in medications:
                st.write(f"- **{med.get('name')}** ({med.get('dosage')})")
                st.caption(f"  Purpose: {med.get('purpose', 'N/A')}")
        else:
            st.write("No medications")
        st.markdown("---")
    
    # Symptoms
    if include_symptoms:
        st.markdown("### Symptom Summary")
        symptoms = report_data.get('symptoms', [])
        if symptoms:
            st.write(f"**Total Symptoms Logged:** {len(symptoms)}")
            
            # Group by severity
            severity_counts = {}
            for symptom in symptoms:
                severity = symptom.get('severity', 'unknown')
                severity_counts[severity] = severity_counts.get(severity, 0) + 1
            
            st.write("**By Severity:**")
            for severity, count in severity_counts.items():
                st.write(f"- {severity.capitalize()}: {count}")
            
            st.write("\n**Recent Symptoms:**")
            for symptom in symptoms[:5]:
                st.write(f"- {symptom.get('name')} ({symptom.get('severity')})")
        else:
            st.write("No symptoms logged")
        st.markdown("---")
    
    # Timeline
    if include_timeline:
        st.markdown("### Timeline Events")
        timeline = report_data.get('timeline', [])
        if timeline:
            st.write(f"**Total Events:** {len(timeline)}")
            
            # Create table data
            import pandas as pd
            table_data = []
            
            for event in timeline[:10]:
                event_type = event.get('type', 'unknown')
                data = event.get('data', {})
                timestamp = event.get('timestamp', '')
                
                # Format date
                if timestamp and isinstance(timestamp, str):
                    try:
                        date_str = timestamp.split('T')[0]  # Get just the date part
                    except:
                        date_str = timestamp[:10]
                else:
                    date_str = 'N/A'
                
                # Get description based on type
                if event_type == 'symptom':
                    description = f"{data.get('name', 'N/A')} ({data.get('severity', 'N/A')})"
                    if data.get('context'):
                        description += f" - {data.get('context')}"
                elif event_type == 'event':
                    description = data.get('description', 'N/A')
                    if data.get('alert_level'):
                        description += f" [Alert: {data.get('alert_level')}]"
                else:
                    description = data.get('description') or data.get('name', 'N/A')
                
                table_data.append({
                    'Date': date_str,
                    'Type': event_type.replace('_', ' ').title(),
                    'Description': description
                })
            
            # Display as table
            df = pd.DataFrame(table_data)
            st.dataframe(df, use_container_width=True, hide_index=True)
        else:
            st.write("No timeline events")
        st.markdown("---")
    
    # AI Insights
    if include_ai_insights:
        st.markdown("### AI-Generated Insights")
        ai_summary = report_data.get('ai_summary', '')
        if ai_summary:
            st.info(ai_summary)
        else:
            st.write("No AI insights available")
        st.markdown("---")
    
    # Download options
    st.subheader("Download Report")
    
    # PDF download button (fixed - no nested state issues)
    if st.button("📄 Generate & Download PDF", type="primary", width="stretch"):
        with st.spinner("Creating PDF document..."):
            try:
                # Call backend API for PDF generation
                import requests
                
                response = requests.post(
                    f"{API_BASE_URL}/api/report/generate",
                    params={
                        "patient_id": patient_id,
                        "start_date": start_date.isoformat(),
                        "end_date": end_date.isoformat(),
                        "format": "pdf"
                    },
                    timeout=30
                )
                
                if response.status_code == 200:
                    # Store PDF in session for download
                    st.session_state.pdf_data = response.content
                    st.success("✅ PDF ready! Click below to download.")
                else:
                    st.error(f"Failed to generate PDF: {response.status_code}")
                    
            except Exception as e:
                st.error(f"Error: {str(e)}")
                st.info("💡 Make sure the backend server is running")
    
    # Show download button if PDF is ready
    if 'pdf_data' in st.session_state and st.session_state.pdf_data:
        st.download_button(
            label="💾 Save PDF to Computer",
            data=st.session_state.pdf_data,
            file_name=f"health_report_{patient_id}_{datetime.now().strftime('%Y%m%d')}.pdf",
            mime="application/pdf",
            type="primary",
            width="stretch"
        )

# Sidebar - Report templates
with st.sidebar:
    st.header("📋 Report Templates")
    
    if st.button("Last 7 Days"):
        st.session_state.template_start = datetime.now() - timedelta(days=7)
        st.session_state.template_end = datetime.now()
    
    if st.button("Last 30 Days"):
        st.session_state.template_start = datetime.now() - timedelta(days=30)
        st.session_state.template_end = datetime.now()
    
    if st.button("Last 90 Days"):
        st.session_state.template_start = datetime.now() - timedelta(days=90)
        st.session_state.template_end = datetime.now()
    
    st.markdown("---")
    
    st.info("""
    **Report Contents:**
    - Patient demographics
    - Active medications
    - Symptom history
    - Timeline events
    - AI-generated insights
    """)

# Footer
st.markdown("---")
st.caption("Reports are generated using data from your health timeline")
