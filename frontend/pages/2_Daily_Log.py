"""
Daily Log Page - Chat Interface
Interactive chat with the AI health assistant.
"""

import streamlit as st
import requests
import json
from datetime import datetime
import sys
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from frontend.utils.api_client import get_api_client
from frontend.utils.session_manager import SessionManager
from frontend.utils.styles import apply_custom_css

st.set_page_config(page_title="Daily Log", page_icon="📝", layout="wide")

# Apply Professional Styles
apply_custom_css()

# Initialize
SessionManager.init_session()
api_client = get_api_client()
patient_id = SessionManager.get_patient_id()

# Header - Clean & Professional
st.title("Daily Health Log")
st.markdown("Chat with your AI health assistant to log symptoms, track medications, and get insights.")
st.markdown("---")

# Chat interface
# Chat interface
st.subheader("Conversation History")

# Display chat history
chat_container = st.container()

with chat_container:
    for message in st.session_state.chat_history:
        role = message['role']
        content = message['content']
        metadata = message.get('metadata', {})
        
        if role == 'user':
            with st.chat_message("user", avatar="👤"):
                st.markdown(content)
        else:
            with st.chat_message("assistant", avatar="🤖"):
                st.markdown(content)
                
                # Show extracted entities if available
                if metadata.get('entities'):
                    entities = metadata['entities']
                    
                    with st.expander("🔍 Extracted Information", expanded=False):
                        symptoms = entities.get('symptoms', [])
                        if symptoms:
                            st.write("**Symptoms:**")
                            for symptom in symptoms:
                                st.write(f"- {symptom.get('name')} ({symptom.get('severity', 'N/A')})")
                        
                        medications = entities.get('medications', [])
                        if medications:
                            st.write("**Medications:**")
                            for med in medications:
                                st.write(f"- {med.get('name')} - {med.get('action', 'mentioned')}")
                
                # Show context if available
                if metadata.get('context'):
                    context = metadata['context']
                    if context.get('potential_side_effects'):
                        st.warning("⚠️ Potential side effect detected")

# Audio Input
audio_value = st.audio_input("🎤 Record voice note")

if audio_value:
    # Use hash of bytes to detect if it's the same audio file
    audio_bytes = audio_value.getvalue()
    import hashlib
    audio_hash = hashlib.md5(audio_bytes).hexdigest()
    
    # Check if we already processed this audio to prevent loop
    if 'last_audio_hash' not in st.session_state or st.session_state.last_audio_hash != audio_hash:
        st.session_state.last_audio_hash = audio_hash
        
        with st.chat_message("user", avatar="👤"):
            st.write("🎤 *Transcribing...*")
            
        try:
            # Prepare files
            files = {"file": ("voice_note.wav", audio_bytes, "audio/wav")}
            
            response = requests.post(
                "http://localhost:8000/api/transcribe",
                files=files,
                timeout=30
            )
            
            if response.status_code == 200:
                result = response.json()
                transcription = result.get('text', '')
                
                # Set the transcription to session state to populate the input box
                # We use a specific key that we'll use as 'key' in chat_input doesn't work for default value easily
                # actually st.chat_input doesn't support 'value'. We might need a text_area or hack it.
                # Standard st.chat_input DOES NOT support default value. 
                # Strategy: Use a text area for editing OR just display it and ask to confirm.
                # BETTER UX: Use a regular text_input/area for the "Edit & Send" phase if voice is used.
                
                st.session_state.voice_draft = transcription
                st.toast("Audio transcribed! You can edit it below.", icon="✅")
                # forcing rerun to show the draft
                st.rerun()
                
            else:
                st.error(f"Transcription error: {response.text}")
                
        except Exception as e:
            st.error(f"Error: {str(e)}")


# Chat Input Logic
# If we have a voice draft, show a different input mechanism or try to pre-fill
# Note: st.chat_input cannot be pre-filled programmatically in standard Streamlit. 
# We will show a specialized "Edit Voice Note" area if a draft exists.

if 'voice_draft' in st.session_state and st.session_state.voice_draft:
    st.info("✏️ **Edit your voice note:**")
    
    # Multiline text area for editing
    edited_text = st.text_area(
        "Edit message", 
        value=st.session_state.voice_draft, 
        height=100, 
        key="voice_edit_box",
        label_visibility="collapsed"
    )
    
    col_send, col_cancel = st.columns([1, 4])
    with col_send:
        if st.button("🚀 Send", type="primary", use_container_width=True):
            # Send the EDITED text
            user_input = edited_text
            # Clear draft
            del st.session_state.voice_draft
            # Proceed to processing logic below...
            st.session_state.user_submitted_text = user_input
            st.rerun()
            
    with col_cancel:
        if st.button("❌ Cancel", use_container_width=True):
            del st.session_state.voice_draft
            st.rerun()
            
    # Stop execution here to wait for user action
    user_input = None 

else:
    # Standard Chat Input
    user_input = st.chat_input("Type your message here...")
    
# Process input (handle both standard chat_input and our custom voice send)
if 'user_submitted_text' in st.session_state:
    user_input = st.session_state.user_submitted_text
    del st.session_state.user_submitted_text

if user_input:
    # Add user message to history
    SessionManager.add_chat_message('user', user_input)
    
    # Display user message immediately
    with st.chat_message("user", avatar="👤"):
        st.markdown(user_input)
    
    # Show processing indicator
    with st.chat_message("assistant", avatar="🤖"):
        with st.spinner("Guardian Agent is thinking..."):
            try:
                # Call REST API endpoint instead of WebSocket
                import requests
                
                # Prepare chat history (last 10 messages for context)
                history = []
                for msg in st.session_state.chat_history[-10:]:
                    history.append({
                        "role": msg['role'],
                        "content": msg['content']
                    })
                
                response = requests.post(
                    "http://localhost:8000/api/chat",
                    json={
                        "message": user_input,
                        "patient_id": patient_id,
                        "chat_history": history
                    },
                    timeout=30
                )
                
                if response.status_code == 200:
                    result = response.json()
                    
                    # Extract response data
                    message_text = result.get('message', 'No response')
                    entities = result.get('entities', {})
                    context = result.get('context', {})
                    
                    # Display AI response
                    st.markdown(message_text)
                    
                    # Show extracted entities
                    if entities.get('symptoms') or entities.get('medications'):
                        with st.expander("🔍 Extracted Information", expanded=True):
                            symptoms = entities.get('symptoms', [])
                            if symptoms:
                                st.write("**Symptoms:**")
                                for symptom in symptoms:
                                    severity = symptom.get('severity', 'N/A')
                                    st.write(f"- {symptom.get('name')} ({severity})")
                            
                            medications = entities.get('medications', [])
                            if medications:
                                st.write("**Medications:**")
                                for med in medications:
                                    action = med.get('action', 'mentioned')
                                    st.write(f"- {med.get('name')} - {action}")
                    
                    # Show alert if high severity
                    highest_alert = context.get('highest_alert', 'low')
                    if highest_alert in ['high', 'critical']:
                        st.error(f"⚠️ Alert Level: {highest_alert.upper()}")
                    
                    # Show potential side effects
                    side_effects = context.get('potential_side_effects', [])
                    if side_effects:
                        st.warning("⚠️ Potential medication side effect detected")
                        for se in side_effects:
                            st.caption(f"• {se.get('symptom')} may be caused by {se.get('medication')}")
                    
                    # Add to session state
                    SessionManager.add_chat_message(
                        'assistant',
                        message_text,
                        metadata={
                            'entities': entities,
                            'context': context
                        }
                    )
                    
                else:
                    error_msg = f"Server error: {response.status_code}"
                    st.error(error_msg)
                    SessionManager.add_chat_message('assistant', f"Error: {error_msg}")
                
            except requests.exceptions.ConnectionError:
                error_msg = "Connection error: Cannot connect to backend server"
                st.error(error_msg)
                st.info("💡 Make sure the backend server is running on port 8000")
                SessionManager.add_chat_message('assistant', error_msg)
            except requests.exceptions.Timeout:
                error_msg = "Request timeout: Server took too long to respond"
                st.error(error_msg)
                SessionManager.add_chat_message('assistant', error_msg)
            except Exception as e:
                error_msg = f"Error: {str(e)}"
                st.error(error_msg)
                SessionManager.add_chat_message('assistant', error_msg)
    
    st.rerun()

# Sidebar - Quick actions
with st.sidebar:
    st.subheader("Quick Actions")
    
    if st.button("Log Symptom", use_container_width=True):
        st.session_state.quick_action = 'log_symptom'
    
    if st.button("Log Medication", use_container_width=True):
        st.session_state.quick_action = 'log_medication'
    
    if st.button("Schedule Update", use_container_width=True):
        st.session_state.quick_action = 'schedule'
    
    st.markdown("---")
    if st.button("Clear Chat", type="primary", use_container_width=True):
        SessionManager.clear_chat()
        st.rerun()
    
    st.markdown("---")
    
    st.subheader("Suggested Prompts")
    
    suggestions = [
        "I'm feeling dizzy",
        "Took my morning meds",
        "Forgot my Metformin last night",
        "Having a headache",
        "Blood pressure reading: 135/85"
    ]
    
    for suggestion in suggestions:
        if st.button(f"💬 {suggestion}", key=f"sug_{suggestion}"):
            # Add to chat
            SessionManager.add_chat_message('user', suggestion)
            st.rerun()
    
    st.markdown("---")
    
    st.info("""
    **Tips:**
    - Be specific about symptoms
    - Mention severity (mild, moderate, severe)
    - Include when it happened
    - Note any triggers
    """)

# Quick action modals
if st.session_state.get('quick_action') == 'log_symptom':
    with st.form("symptom_form"):
        st.subheader("Log a Symptom")
        st.caption("✅ Data is securely stored in the Neo4j Knowledge Graph")
        
        symptom_name = st.text_input("Symptom name")
        severity = st.selectbox("Severity", ["mild", "moderate", "severe", "critical"])
        description = st.text_area("Description")
        
        submitted = st.form_submit_button("Submit")
        if submitted and symptom_name:
            success = api_client.log_symptom(patient_id, {
                'name': symptom_name,
                'severity': severity,
                'description': description,
                'timestamp': datetime.now().isoformat()
            })
            if success:
                st.success("✅ Symptom logged successfully!")
                st.session_state.quick_action = None
                st.rerun()

# Log Medication Form
if st.session_state.get('quick_action') == 'log_medication':
    with st.form("medication_form"):
        st.subheader("Log Medication Intake")
        
        # specific note about Neo4j
        st.caption("✅ Data is securely stored in the Neo4j Knowledge Graph")
        
        # Get patient's medications
        meds_list = api_client.get_medications(patient_id)
        med_names = [m.get('name') for m in meds_list] if meds_list else []
        
        col1, col2 = st.columns(2)
        with col1:
            if med_names:
                med_name = st.selectbox("Select Medication", med_names)
            else:
                med_name = st.text_input("Medication Name")
        
        with col2:
            status = st.selectbox("Status", ["Taken on time", "Taken late", "Missed", "Skipped"])
            
        notes = st.text_input("Notes (optional)", placeholder="e.g., took with food")
        
        submitted = st.form_submit_button("Log Dose")
        
        if submitted and med_name:
            # Create event data
            event_data = {
                'event_type': 'medication_taken' if 'Taken' in status else 'medication_missed',
                'description': f"{status}: {med_name}",
                'alert_level': 'low' if 'Taken' in status else 'medium',
                'metadata': {
                    'medication': med_name,
                    'status': status,
                    'notes': notes
                }
            }
            
            success = api_client.log_event(patient_id, event_data)
            
            if success:
                st.success(f"✅ Logged {med_name}: {status}")
                st.session_state.quick_action = None
                st.rerun()

# Footer
st.markdown("---")
st.caption(f"Connected as: {patient_id} | Chat history: {len(st.session_state.chat_history)} messages")
