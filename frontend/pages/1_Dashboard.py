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
from frontend.utils.config import API_BASE_URL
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
def calculate_health_score(timeline_data, medications_count, conditions):
    """Calculate health score and math breakdown based on real data."""
    base_score = 100
    breakdown = []
    
    # 1. Deduct for chronic conditions baseline
    for cond in conditions:
        severity = str(cond.get('severity', '')).lower()
        c_name = cond.get('name', 'Unknown')
        if severity == 'severe':
            base_score -= 10
            breakdown.append({"reason": f"Severe condition: {c_name}", "pts": -10})
        elif severity == 'moderate':
            base_score -= 5
            breakdown.append({"reason": f"Moderate condition: {c_name}", "pts": -5})
        elif severity == 'mild':
            base_score -= 3
            breakdown.append({"reason": f"Mild condition: {c_name}", "pts": -3})
        else:
            base_score -= 5 # Default penalty for having a chronic condition
            breakdown.append({"reason": f"Chronic condition: {c_name}", "pts": -5})
            
    # 2. Deduct for medication load (dependence + polypharmacy)
    if medications_count > 0:
        base_score -= medications_count * 1 # 1 point per regular daily pill
        breakdown.append({"reason": f"{medications_count} Active Medication(s)", "pts": -medications_count})
        if medications_count > 4:
            poly_penalty = (medications_count - 4) * 2
            base_score -= poly_penalty # Steeper polypharmacy penalty
            breakdown.append({"reason": f"Polypharmacy (>{4} meds)", "pts": -poly_penalty})
    
    # 3. Deduct for acute severe timeline events (last 7 days)
    for item in timeline_data:
        t_date = item.get('timestamp', '')[:10]
        if item.get('type') == 'symptom':
            severity = item.get('data', {}).get('severity', '').lower()
            s_name = item.get('data', {}).get('name', 'Unknown')
            if severity == 'critical':
                base_score -= 15
                breakdown.append({"reason": f"Critical logged symptom: {s_name} ({t_date})", "pts": -15})
            elif severity == 'severe':
                base_score -= 10
                breakdown.append({"reason": f"Severe logged symptom: {s_name} ({t_date})", "pts": -10})
            elif severity == 'moderate':
                base_score -= 5
                breakdown.append({"reason": f"Moderate logged symptom: {s_name} ({t_date})", "pts": -5})
        elif item.get('type') == 'event' and 'missed' in str(item.get('data', {}).get('event_type', '')).lower():
            # Penalty for missing medication doses documented on the timeline
            base_score -= 5
            breakdown.append({"reason": f"Missed Medication Dose ({t_date})", "pts": -5})
            
    # Ensure score remains within 0-100 bounds
    final_score = max(0, min(100, base_score))
    return final_score, breakdown

health_score, score_breakdown = calculate_health_score(timeline, len(medications), patient_data.get('conditions', []))

# Top Layout - High Level overview Left, Score Right
top_left, top_right = st.columns([3, 1])

with top_left:
    # Top metrics - Clean Professional
    col1, col2, col3 = st.columns(3)
    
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
        
with top_right:
    # Determine color and text based on score
    if health_score >= 85:
        status_text = "Excellent Standing"
        delta_color = "normal"
    elif health_score >= 70:
        status_text = "Good Standing"
        delta_color = "normal"
    elif health_score >= 50:
        status_text = "Requires Attention"
        delta_color = "off"
    else:
        status_text = "Critical: Consult Doctor"
        delta_color = "inverse"
        
    # Use standard (?) tooltip instead of expander
    help_text = (
        "This dynamic score starts at 100.\n\n"
        "It deducts points for active chronic conditions based on severity, "
        "reduces points for high medication dependence/polypharmacy, "
        "and is penalized immediately for logging severe acute symptoms "
        "or missing medications over the last 7 days."
    )
        
    st.metric(
        label="Overall Health Score",
        value=f"{health_score}/100",
        delta=status_text,
        delta_color=delta_color,
        help=help_text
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
            f"{API_BASE_URL}/api/patient/{patient_id}/medications/adherence/today",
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
                        if st.button("Mark Taken", key=f"taken_{med_name}", width="stretch"):
                            try:
                                response = requests.post(
                                    f"{API_BASE_URL}/api/patient/{patient_id}/medications/{med_name}/taken",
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
    
    # 1. Symptom - Side Effect Overlapping (Data Agnostic)
    for med in medications:
        med_name = med.get('name', 'Unknown')
        med_side_effects = api_client.get_side_effects(med_name)
        if med_side_effects:
             lower_se = [se.lower() for se in med_side_effects]
             for symp_name, severity in recent_symptoms.items():
                 # Check if the recent symptom maps to a known side effect of their pills
                 if any(symp_name in se or se in symp_name for se in lower_se):
                     recommendations.append({
                         "title": f"Possible Side Effect: {symp_name.title()}",
                         "message": f"Your recent {severity} {symp_name} may be related to {med_name}. Please monitor.",
                         "type": "warning"
                     })
    
    # 2. General Severe Symptoms Warning
    for symp_name, severity in recent_symptoms.items():
        if severity in ['severe', 'critical']:
            recommendations.append({
                 "title": f"High Severity Symptom",
                 "message": f"You logged a {severity} {symp_name}. Consider contacting your healthcare provider.",
                 "type": "error"
            })
            
    # 3. Missed Meds Analysis from Timeline
    missed_count = sum(1 for item in timeline if item.get('type') == 'event' and 'missed' in str(item.get('data', {}).get('event_type', '')).lower())
    if missed_count > 0:
        recommendations.append({
             "title": "Adherence Alert",
             "message": f"You missed {missed_count} medication doses recently. Consistency is critical for your treatment plan.",
             "type": "warning"
        })
        
    # 4. Condition Management Tips
    for cond in patient_data.get('conditions', []):
        c_name = cond.get('name', 'Unknown')
        recommendations.append({
            "title": f"Managing {c_name}",
            "message": f"Stay consistent with your care plan for {c_name}. Track specific symptoms daily.",
            "type": "info"
        })
        
    # 5. Generic Health Fallback (Dynamic based on score)
    if health_score >= 85:
        recommendations.append({
            "title": "Excellent Baseline",
            "message": "Your health metrics look great. Keep up your current activity levels and medication adherence.",
            "type": "success"
        })
    elif health_score >= 70:
        recommendations.append({
             "title": "Daily Health Goal",
             "message": "Ensure adequate hydration (1.5 - 2L) and light activity to support overall wellness.",
             "type": "success"
        })
    elif health_score >= 50:
        recommendations.append({
            "title": "Health Needs Attention",
            "message": "We have detected some underlying health risks in your profile. Please monitor your daily symptoms closely.",
            "type": "warning"
        })
    else:
        recommendations.append({
            "title": "Critical Intervention Needed",
            "message": "Your health metrics are critically low. Please prioritize a consultation with your primary physician.",
            "type": "error"
        })
    
    # Deduplicate to avoid spamming the same insight twice
    unique_rec_titles = set()
    final_recs = []
    for r in recommendations:
        if r['title'] not in unique_rec_titles:
            unique_rec_titles.add(r['title'])
            final_recs.append(r)
            
    # Display top 4 most relevant recommendations
    if final_recs:
        for rec in final_recs[:4]:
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
    
    # Conditions list
    st.subheader("Diagnosed Conditions")
    
    conditions = patient_data.get('conditions', [])
    if conditions:
        for condition in conditions:
            st.markdown(f"**{condition.get('name', 'Unknown')}**")
    else:
        st.info("No conditions on record")

# Removed 7-day symptom trend graph - keeping dashboard focused on actionable insights

# Footer
st.markdown("---")
st.caption("Dashboard updates in real-time | Last refreshed: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
