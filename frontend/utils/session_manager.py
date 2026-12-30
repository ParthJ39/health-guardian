"""
Session state manager for Streamlit app.
Manages user session data and state persistence.
"""

import streamlit as st
from typing import Any, Optional


class SessionManager:
    """Manages Streamlit session state."""
    
    @staticmethod
    def init_session():
        """Initialize session state with default values."""
        
        # Patient ID (don't set default here, let selector handle it)
        if 'patient_id' not in st.session_state:
            st.session_state.patient_id = None
        
        # Available patients list
        if 'available_patients' not in st.session_state:
            try:
                from frontend.utils.api_client import get_api_client
                client = get_api_client()
                patients = client.get_all_patients()
                if patients:
                    st.session_state.available_patients = [
                        {"id": p.get("id"), "name": p.get("name")} for p in patients if p.get("id")
                    ]
                else:
                    st.session_state.available_patients = []
            except Exception:
                st.session_state.available_patients = []
        
        # Chat history
        if 'chat_history' not in st.session_state:
            st.session_state.chat_history = []
        
        # Current page
        if 'current_page' not in st.session_state:
            st.session_state.current_page = 'Dashboard'
        
        # Patient data cache
        if 'patient_data' not in st.session_state:
            st.session_state.patient_data = None
        
        # Medications cache
        if 'medications' not in st.session_state:
            st.session_state.medications = []
        
        # WebSocket connection status
        if 'ws_connected' not in st.session_state:
            st.session_state.ws_connected = False
        
        # Last refresh time
        if 'last_refresh' not in st.session_state:
            st.session_state.last_refresh = None
    
    @staticmethod
    def get(key: str, default: Any = None) -> Any:
        """Get value from session state.
        
        Args:
            key: Session key
            default: Default value if key not found
            
        Returns:
            Session value or default
        """
        return st.session_state.get(key, default)
    
    @staticmethod
    def set(key: str, value: Any):
        """Set value in session state.
        
        Args:
            key: Session key
            value: Value to set
        """
        st.session_state[key] = value
    
    @staticmethod
    def clear_cache():
        """Clear cached patient data."""
        st.session_state.patient_data = None
        st.session_state.medications = []
    
    @staticmethod
    def add_chat_message(role: str, content: str, metadata: Optional[dict] = None):
        """Add message to chat history.
        
        Args:
            role: 'user' or 'assistant'
            content: Message content
            metadata: Optional metadata dict
        """
        message = {
            'role': role,
            'content': content,
            'metadata': metadata or {}
        }
        st.session_state.chat_history.append(message)
    
    @staticmethod
    def clear_chat():
        """Clear chat history."""
        st.session_state.chat_history = []
    
    @staticmethod
    def get_patient_id() -> str:
        """Get current patient ID.
        
        Returns:
            Patient ID
        """
        patient_id = st.session_state.get('patient_id')
        # If none selected, use first available
        if not patient_id:
            available = st.session_state.get('available_patients', [])
            if available:
                patient_id = available[0]['id']
                st.session_state.patient_id = patient_id
            else:
                patient_id = 'PAT001'  # Ultimate fallback
        return patient_id
    
    @staticmethod
    def set_patient_id(patient_id: str):
        """Set current patient ID.
        
        Args:
            patient_id: Patient identifier
        """
        st.session_state.patient_id = patient_id
        # Clear cache when changing patient
        SessionManager.clear_cache()


# Initialize session on import
SessionManager.init_session()
