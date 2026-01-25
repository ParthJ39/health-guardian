"""
Dashboard Page - Health Overview
Shows patient's health status, alerts, and today's medications.
"""

import streamlit as st
import plotly.graph_objects as go
import plotly.express as px
from datetime import datetime, timedelta
import requests
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.components.patient_selector import render_patient_selector
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Dashboard", page_icon="🏥", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()

# Render patient selector in sidebar
render_patient_selector()

patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Health Overview")
st.markdown("---")

# Get patient data
patient_data = api_client.get_patient(patient_id)
medications = api_client.get_medications(patient_id)
timeline = api_client.get_timeline(patient_id, days=7)

if not patient_data:
    st.error("Could not load patient data")
    st.stop()

# Calculate Health Score
def calculate_health_score(timeline_data, medications_count):
    """Calculate health score based on real data."""
    base_score = 100
    
    # Deduct for severe symptoms (last 7 days)
    for item in timeline_data:
        if item.get('type') == 'symptom':
            severity = item.get('data', {}).get('severity', '').lower()
            if severity == 'critical':
                base_score -= 15
            elif severity == 'severe':
                base_score -= 10
            elif severity == 'moderate':
                base_score -= 5
    
    # Deduct for high medication count (polypharmacy risk)
    if medications_count > 5:
        base_score -= (medications_count - 5) * 2
    
    # Ensure score is between 0-100
    return max(0, min(100, base_score))

health_score = calculate_health_score(timeline, len(medications))

# Top metrics - Clean Professional
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric(
        label="Active Conditions",
        value=len(patient_data.get('conditions', [])),
        help="Chronic conditions diagnosed"
    )

with col2:
    st.metric(
        label="Active Medications",
        value=len(medications),
        help="Currently prescribed medications"
    )

with col3:
    # Count recent symptoms (last 7 days)
    symptoms_7d = [item for item in timeline if item.get('type') == 'symptom']
    st.metric(
        label="Recent Symptoms",
        value=len(symptoms_7d),
        delta=f"Last 7 days",
        help="Symptoms logged in past week"
    )

with col4:
    st.metric(
        label="Overall Health Score",
        value=f"{health_score}/100",
        delta="Good Standing" if health_score >= 75 else "Needs Review",
        delta_color="normal" if health_score >= 75 else "inverse",
    )

st.markdown("---")

# Main content - 2 columns
left_col, right_col = st.columns([2, 1])

with left_col:
    st.subheader("Today's Medications")
    
    # Get list of medications taken today
    taken_today = []
    try:
        response = requests.get(
            f"http://localhost:8000/api/patient/{patient_id}/medications/adherence/today",
            timeout=5
        )
        if response.status_code == 200:
            taken_today = response.json().get('medications_taken_today', [])
    except:
        pass  # Fail silently
    
    if medications:
        for med in medications:
            med_name = med.get('name', 'Unknown')
            dosage = med.get('dosage', 'N/A')
            is_taken = med_name in taken_today
            
            # Professional status indicator
            status_text = "(Completed)" if is_taken else ""
            expander_label = f"{med_name} · {dosage} {status_text}"
            
            with st.expander(expander_label, expanded=not is_taken):
                col_info, col_action = st.columns([3, 1])
                
                with col_info:
                    st.markdown(f"**Purpose:** {med.get('purpose', 'N/A')}")
                    st.markdown(f"**Frequency:** {med.get('frequency', 'N/A')}")
                    
                    # Side effects
                    side_effects = api_client.get_side_effects(med_name)
                    if side_effects:
                        st.caption(f"Monitor for: {', '.join(side_effects[:3])}")
                
                with col_action:
                    # Show taken status or button
                    if is_taken:
                        st.success("Taken Today")
                    else:
                        # Functional "Mark as taken" button
                        if st.button("Mark Taken", key=f"taken_{med_name}", use_container_width=True):
                            try:
                                response = requests.post(
                                    f"http://localhost:8000/api/patient/{patient_id}/medications/{med_name}/taken",
                                    timeout=5
                                )
                                if response.status_code == 200:
                                    st.success("Logged! Refreshing...")
                                    if hasattr(st, 'cache_data'):
                                        st.cache_data.clear()
                                    import time
                                    time.sleep(0.5)
                                    st.rerun()
                                else:
                                    st.error(f"Failed: {response.status_code}")
                            except Exception as e:
                                st.error(f"Error: {str(e)}")
        
    else:
        st.info("No active medications prescribed.")
    
    # Recent Activity - Clean List
    st.markdown("---")
    st.subheader("Recent Activity")
    
    if timeline:
        for i, item in enumerate(timeline[:8]):  # Show last 8
            event_type = item.get('type', 'unknown')
            data = item.get('data', {})
            timestamp = item.get('timestamp', '')
            date_str = timestamp.split('T')[0] if 'T' in timestamp else ''
            
            if event_type == 'symptom':
                name = data.get('name', 'Unknown')
                severity = data.get('severity', 'unknown').lower()
                description = data.get('description', '')
                
                # HTML Badge for severity
                badge_class = f"badge-{severity}" if severity in ['mild', 'moderate', 'severe', 'critical'] else "badge-secondary"
                
                st.markdown(f"""
                <div class="activity-item">
                    <div style="display:flex; justify-content:space-between; align-items:center;">
                        <strong>{name.title()}</strong>
                        <span class="badge {badge_class}">{severity.upper()}</span>
                    </div>
                    <div style="margin-top:4px; font-size:0.9rem;">{description}</div>
                    <div class="activity-time">{date_str}</div>
                </div>
                """, unsafe_allow_html=True)
                
            elif event_type == 'event':
                desc = data.get('description', 'Unknown')
                st.markdown(f"""
                <div class="activity-item">
                    <div style="font-weight:600; color:#1f77b4;">Event Logged</div>
                    <div style="margin-top:4px; font-size:0.9rem;">{desc}</div>
                    <div class="activity-time">{date_str}</div>
                </div>
                """, unsafe_allow_html=True)
            
    else:
        st.info("No recent activity recorded.")

with right_col:
    # Personalized Health Recommendations
    st.subheader("Personalized Insights")
    
    # Analyze patient's historical data
    current_meds = [m.get('name', '').lower() for m in medications]
    conditions = [c.get('name', '').lower() for c in patient_data.get('conditions', [])]
    
    # Analyze recent symptoms from timeline
    recent_symptoms = {}
    for item in timeline:
        if item.get('type') == 'symptom':
            symptom_name = item.get('data', {}).get('name', '').lower()
            severity = item.get('data', {}).get('severity', '').lower()
            if symptom_name:
                recent_symptoms[symptom_name] = severity
    
    recommendations = []
    
    # PERSONALIZED: Based on actual recent dizziness symptoms
    if 'dizziness' in recent_symptoms:
        severity = recent_symptoms['dizziness']
        if 'lisinopril' in current_meds or 'amlodipine' in current_meds:
            recommendations.append({
                "title": "Symptom Alert: Dizziness",
                "message": f"Recorded {severity} dizziness. Recommended: Stand up slowly, stay hydrated, and monitor blood pressure.",
                "type": "warning"
            })
    
    # PERSONALIZED: Diabetes management
    if any('metformin' in med for med in current_meds):
        recommendations.append({
            "title": "Activity Goal",
            "message": "To optimize Metformin effectiveness, aim for a 15-minute walk after your largest meal today.",
            "type": "info"
        })
    
    # PERSONALIZED: Cognitive support
    if any('donepezil' in med or 'memantine' in med for med in current_meds):
        if 'confusion' in recent_symptoms or 'forgetfulness' in recent_symptoms:
            recommendations.append({
                "title": "Care Strategy",
                "message": "Recent confusion noted. Suggest maintaining a consistent daily schedule and using visual cues.",
                "type": "warning"
            })
        else:
            recommendations.append({
                "title": "Cognitive Maintenance",
                "message": "Engage in cognitive exercises like puzzles or reminiscence therapy today.",
                "type": "info"
            })
    
    # PERSONALIZED: Sleep hygiene
    if 'sleep disturbance' in recent_symptoms:
        if 'melatonin' in current_meds:
            recommendations.append({
                "title": "Sleep Protocol",
                "message": "Consistent Melatonin timing is key. Ensure a dark, quiet environment 60 mins before bed.",
                "type": "warning"
            })
    
    # PERSONALIZED: Hypertension
    if 'hypertension' in conditions:
         if 'dizziness' in recent_symptoms:
            recommendations.append({
                "title": "BP Monitoring Required",
                "message": "Hypertension + Dizziness detected. Please check and log blood pressure today.",
                "type": "error"
            })
    
    # PERSONALIZED: Pain management
    if 'aspirin' in current_meds:
        recommendations.append({
            "title": "Health Tip",
            "message": "Aspirin regimen active. Moderate physical activity is recommended for cardiovascular health.",
            "type": "success"
        })
    
    # PERSONALIZED: Nausea
    if 'nausea' in recent_symptoms:
        recommendations.append({
            "title": "Medication Administration",
            "message": "For recent nausea: Take oral medications with a small meal to reduce gastric irritation.",
            "type": "warning"
        })
    
    # General hydration
    recommendations.append({
        "title": "Hydration Status",
        "message": "Ensure adequate water intake (1.5 - 2L) to support medication metabolism.",
        "type": "info"
    })
    
    # Display top 4 most relevant recommendations
    if recommendations:
        for rec in recommendations[:4]:
            if rec["type"] == "warning":
                st.warning(f"**{rec['title']}**\n\n{rec['message']}")
            elif rec["type"] == "error":
                st.error(f"**{rec['title']}**\n\n{rec['message']}")
            elif rec["type"] == "success":
                st.success(f"**{rec['title']}**\n\n{rec['message']}")
            else:
                st.info(f"**{rec['title']}**\n\n{rec['message']}")
    else:
        st.success("No critical recommendations.")
    
    st.markdown("---")
    
    # Health Score Gauge
    st.subheader("Health Score")
    
    # Determine color based on score
    if health_score >= 80:
        bar_color = "green"
    elif health_score >= 60:
        bar_color = "orange"
    else:
        bar_color = "red"
    
    fig = go.Figure(go.Indicator(
        mode="gauge+number",
        value=health_score,
        domain={'x': [0, 1], 'y': [0, 1]},
        gauge={
            'axis': {'range': [None, 100]},
            'bar': {'color': bar_color},
            'steps': [
                {'range': [0, 50], 'color': "rgba(255,0,0,0.1)"},
                {'range': [50, 75], 'color': "rgba(255,165,0,0.1)"},
                {'range': [75, 100], 'color': "rgba(0,255,0,0.1)"}
            ],
            'threshold': {
                'line': {'color': "darkgreen", 'width': 4},
                'thickness': 0.75,
                'value': 90
            }
        }
    ))
    
    fig.update_layout(height=200, margin=dict(l=20, r=20, t=20, b=20))
    st.plotly_chart(fig, use_container_width=True)
    
    st.caption(f"""
    **Score Factors:**
    - Symptom severity
    - Medication count
    - Recent health events
    """)
    
    st.markdown("---")
    
    # Conditions list
    st.subheader("Diagnosed Conditions")
    
    conditions = patient_data.get('conditions', [])
    if conditions:
        for condition in conditions:
            st.markdown(f"**{condition.get('name', 'Unknown')}**")
            if condition.get('icd10_code'):
                st.caption(f"ICD-10: {condition.get('icd10_code')}")
    else:
        st.info("No conditions on record")

# Removed 7-day symptom trend graph - keeping dashboard focused on actionable insights

# Footer
st.markdown("---")
st.caption("Dashboard updates in real-time | Last refreshed: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
