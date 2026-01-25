"""
Shared CSS styles for the application to ensure a professional, mature UI.
"""
import streamlit as st

def apply_custom_css():
    """Apply global professional CSS styles."""
    st.markdown("""
    <style>
        /* Global Font */
        .stApp {
            font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }
        
        /* Severity Badges (Shared) */
        .badge {
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 0.75rem;
            font-weight: 600;
            display: inline-block;
            text-transform: uppercase;
            letter-spacing: 0.5px;
        }
        .badge-mild { background-color: #e6f4ea; color: #1e7e34; }
        .badge-moderate { background-color: #fff3cd; color: #856404; }
        .badge-severe { background-color: #f8d7da; color: #721c24; }
        .badge-critical { background-color: #dc3545; color: white; }
        .badge-secondary { background-color: #e2e3e5; color: #383d41; }
        .badge-info { background-color: #d1ecf1; color: #0c5460; }
        
        /* Section Headers - Structural only */
        h1 { font-weight: 700 !important; }
        h2 { font-weight: 600 !important; }
        h3 { 
            font-weight: 600 !important;
            padding-bottom: 0.5rem;
            margin-top: 1.5rem !important;
        }
        
        /* Activity Items */
        .activity-item {
            padding: 12px 0;
            border-bottom: 1px solid #444; /* Darker border for compatibility */
            opacity: 0.9;
        }
        .activity-header {
            display: flex; 
            justify-content: space-between; 
            align-items: center;
            margin-bottom: 4px;
        }
        .activity-title { font-weight: 600; }
        .activity-time { font-size: 0.8rem; opacity: 0.7; }
        
        /* Custom Buttons */
        .stButton button {
            font-weight: 500;
            border-radius: 6px;
        }
        
        /* Expander styling */
        .streamlit-expanderHeader {
            font-weight: 500;
        }
    </style>
    """, unsafe_allow_html=True)
