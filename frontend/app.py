"""
Family Health Guardian - Streamlit Frontend
Main application entry point.
"""

import streamlit as st
import sys
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.components.patient_selector import render_patient_selector
from frontend.utils.styles import apply_custom_css
import streamlit as st

# Page configuration
st.set_page_config(
    page_title="Health Guardian",
    page_icon="🏥",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Apply global styles
apply_custom_css()

# Initialize session
SessionManager.init_session()

# Render patient selector in sidebar
render_patient_selector()

# --- Landing Page Content ---

# Hero Section
st.title("Health Guardian")
st.markdown("#### Intelligent care management for your family.")

st.markdown("""
<div style="padding: 15px 0; font-size: 1.1rem; color: #666;">
    Bridging the gap between medical history and daily care with AI-powered insights.
</div>
""", unsafe_allow_html=True)

st.divider()

# Core Features (Simplified)
col1, col2 = st.columns([1, 1])

with col1:
    st.subheader("Why Health Guardian?")
    st.markdown("""
    *   **Holistic Tracking**: Connects symptoms, medications, and lifestyle.
    *   **Personalized Insights**: Adapts to individual patient history.
    *   **Caregiver Support**: Reduces mental load with smart alerts.
    """)

with col2:
    st.subheader("Key Capabilities")
    st.markdown("""
    *   **Smart Timeline**: Visual health history.
    *   **Risk Detection**: Proactive medication safety checks.
    *   **Doctor Reports**: One-click clinical summaries.
    """)

st.divider()

# Demo Section (Fixed styling)
st.subheader("Try the Demo")

st.info("👈 **Select a profile from the sidebar** to start exploring with real patient scenarios.")

# Get current patient context
patient_id = SessionManager.get_patient_id()
api_client = get_api_client()
patient_data = api_client.get_patient(patient_id)

if patient_data:
    st.caption(f"Active Profile: **{patient_data.get('name', 'Unknown')}**")

# Footer
st.markdown("---")
st.markdown(
    """
    <div style="text-align: center; color: #888; padding: 20px;">
        Powered by <strong>Health Guardian</strong>
    </div>
    """, 
    unsafe_allow_html=True
)
