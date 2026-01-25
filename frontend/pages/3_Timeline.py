"""
Timeline Page - Health History Visualization
Shows patient's health timeline with symptoms, medications, and events.
"""

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, timedelta
import pandas as pd
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Timeline", page_icon="📊", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()
patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Health Timeline")
st.markdown("Visualize your health history over time")
st.markdown("---")

# Date range selector
col1, col2 = st.columns(2)

with col1:
    days_back = st.selectbox(
        "Time Period",
        options=[7, 14, 30, 90],
        index=2,
        format_func=lambda x: f"Last {x} days"
    )

with col2:
    st.metric("Timeline Span", f"{days_back} days")

# Get timeline data
timeline_data = api_client.get_timeline(patient_id, days=days_back)
symptoms_data = api_client.get_symptoms(patient_id)
medications = api_client.get_medications(patient_id)

st.markdown("---")

# Timeline visualization
st.subheader("Event Timeline")

if timeline_data:
    # Prepare data for visualization
    events_list = []
    
    for item in timeline_data:
        event_type = item.get('type', 'unknown')
        data = item.get('data', {})
        timestamp_str = item.get('timestamp', '')
        
        if not timestamp_str and 'timestamp' in data:
            timestamp_str = data.get('timestamp', '')
        
        # Format date nicely
        if timestamp_str and isinstance(timestamp_str, str):
            try:
                # Extract just the date part
                date_str = timestamp_str.split('T')[0]
            except:
                date_str = str(timestamp_str)[:10] if timestamp_str else 'N/A'
        else:
            date_str = 'N/A'
        
        if event_type == 'symptom':
            description = f"{data.get('name', 'Unknown')} ({data.get('severity', 'N/A')})"
            if data.get('context'):
                description += f" - {data.get('context')}"
            
            events_list.append({
                'Date': date_str,
                'Type': 'Symptom',
                'Description': description,
                'Severity': data.get('severity', 'unknown')
            })
        elif event_type == 'event':
            description = data.get('description', 'Unknown')
            if data.get('alert_level'):
                description += f" [Alert: {data.get('alert_level')}]"
            
            events_list.append({
                'Date': date_str,
                'Type': 'Event',
                'Description': description,
                'Severity': 'info'
            })
    
    if events_list:
        # Create DataFrame
        df = pd.DataFrame(events_list)
        
        # Display as table
        st.dataframe(
            df,
            use_container_width=True,
            hide_index=True
        )
        
        # Count by type
        type_counts = df['Type'].value_counts()
        
        col_a, col_b = st.columns(2)
        
        with col_a:
            fig = px.pie(
                values=type_counts.values,
                names=type_counts.index,
                title='Events by Type'
            )
            st.plotly_chart(fig, use_container_width=True)
        
        with col_b:
            # Symptom severity breakdown
            symptom_df = df[df['Type'] == 'Symptom']
            if not symptom_df.empty:
                severity_counts = symptom_df['Severity'].value_counts()
                
                fig = px.bar(
                    x=severity_counts.index,
                    y=severity_counts.values,
                    labels={'x': 'Severity', 'y': 'Count'},
                    title='Symptom Severity Distribution',
                    color=severity_counts.index,
                    color_discrete_map={
                        'mild': 'green',
                        'moderate': 'yellow',
                        'severe': 'orange',
                        'critical': 'red'
                    }
                )
                st.plotly_chart(fig, use_container_width=True)
    else:
        st.info("No timeline events to display")
else:
    st.info("No timeline data available")

st.markdown("---")

# Symptom patterns
st.subheader("Symptom Patterns")

if symptoms_data:
    # Group symptoms by name
    symptom_names = {}
    for symptom in symptoms_data:
        name = symptom.get('name', 'Unknown')
        if name not in symptom_names:
            symptom_names[name] = 0
        symptom_names[name] += 1
    
    if symptom_names:
        # Create bar chart
        fig = px.bar(
            x=list(symptom_names.keys()),
            y=list(symptom_names.values()),
            labels={'x': 'Symptom', 'y': 'Occurrences'},
            title=f'Most Common Symptoms (Last {days_back} days)'
        )
        st.plotly_chart(fig, use_container_width=True)
        
        # Detailed breakdown
        st.subheader("Detailed Symptom Log")
        
        for symptom in symptoms_data[:20]:  # Show last 20
            col_x, col_y, col_z = st.columns([2, 1, 3])
            
            with col_x:
                st.write(f"**{symptom.get('name', 'Unknown')}**")
            
            with col_y:
                severity = symptom.get('severity', 'unknown').lower()
                badge_class = f"badge-{severity}" if severity in ['mild', 'moderate', 'severe', 'critical'] else "badge-secondary"
                st.markdown(f'<span class="badge {badge_class}">{severity.upper()}</span>', unsafe_allow_html=True)
            
            with col_z:
                st.caption(symptom.get('description', 'No description')[:100])
            
            st.divider()
else:
    st.info("No symptoms logged yet")

st.markdown("---")

# Medication adherence
st.subheader("Medication Overview")

if medications:
    for med in medications:
        with st.expander(f"{med.get('name', 'Unknown')}", expanded=False):
            st.write(f"**Dosage:** {med.get('dosage', 'N/A')}")
            st.write(f"**Frequency:** {med.get('frequency', 'N/A')}")
            st.write(f"**Purpose:** {med.get('purpose', 'N/A')}")
else:
    st.info("No medications on record")

# Footer
st.markdown("---")
st.caption(f"Timeline data for patient {patient_id} | Last {days_back} days")
