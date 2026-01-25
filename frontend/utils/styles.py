"""
Shared CSS styles for the application to ensure a professional, mature UI.
"""
import streamlit as st

def apply_custom_css():
    """Apply global professional CSS styles."""
    st.markdown("""
    <style>
        /* Global Font & Colors */
        .stApp {
            font-family: 'Segoe UI', Roboto, Helvetica, Arial, sans-serif;
        }
        
        /* Clean Cards / Metrics */
        .stMetric {
            background-color: #f8f9fa;
            border: 1px solid #e9ecef;
            padding: 15px;
            border-radius: 8px;
            box-shadow: 0 1px 2px rgba(0,0,0,0.05);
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
        .badge-mild { background-color: #e6f4ea; color: #1e7e34; border: 1px solid #c3e6cb; }
        .badge-moderate { background-color: #fff3cd; color: #856404; border: 1px solid #ffeeba; }
        .badge-severe { background-color: #f8d7da; color: #721c24; border: 1px solid #f5c6cb; }
        .badge-critical { background-color: #dc3545; color: white; border: 1px solid #dc3545; }
        .badge-secondary { background-color: #e2e3e5; color: #383d41; border: 1px solid #d6d8db; }
        .badge-info { background-color: #d1ecf1; color: #0c5460; border: 1px solid #bee5eb; }
        
        /* Section Headers */
        h1 {
            font-weight: 700 !important;
            color: #2c3e50 !important;
            font-size: 2.2rem !important;
        }
        h2 {
            font-weight: 600 !important;
            color: #34495e !important;
            font-size: 1.8rem !important;
        }
        h3 {
            font-weight: 600 !important;
            font-size: 1.3rem !important;
            color: #344767 !important;
            padding-bottom: 0.5rem;
            margin-top: 1.5rem !important;
        }
        
        /* Activity Items */
        .activity-item {
            padding: 12px 0;
            border-bottom: 1px solid #eee;
            transition: background-color 0.2s;
        }
        .activity-item:hover {
            /* No background change to support dark mode */
        }
        .activity-header {
            display: flex; 
            justify-content: space-between; 
            align-items: center;
            margin-bottom: 4px;
        }
        .activity-title {
            font-weight: 600;
            color: #2c3e50;
        }
        .activity-time {
            font-size: 0.8rem;
            color: #95a5a6;
        }
        
        /* Chat & Messages */
        .chat-message {
            padding: 1rem;
            border-radius: 8px;
            margin-bottom: 1rem;
            border: 1px solid #eee;
        }
        .user-message {
            background-color: #f0f7ff;
            border-color: #cce5ff;
        }
        .assistant-message {
            background-color: #ffffff;
            border-color: #e9ecef;
        }
        
        /* Custom Buttons */
        .stButton button {
            font-weight: 500;
            border-radius: 6px;
        }
        
        /* Expander styling */
        .streamlit-expanderHeader {
            font-weight: 500;
            color: #495057;
        }
    </style>
    """, unsafe_allow_html=True)
