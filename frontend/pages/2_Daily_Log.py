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
from frontend.utils.config import API_BASE_URL, WS_BASE_URL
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
                f"{API_BASE_URL}/api/transcribe",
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
                
                st.session_state.input_draft = transcription
                st.toast("Audio transcribed! You can edit it below.", icon="✅")
                # forcing rerun to show the draft
                st.rerun()
                
            else:
                st.error(f"Transcription error: {response.text}")
                
        except Exception as e:
            st.error(f"Error: {str(e)}")


# Chat Input Logic
# If we have an input draft, show a different input mechanism or try to pre-fill
# Note: st.chat_input cannot be pre-filled programmatically in standard Streamlit. 
# We will show a specialized "Edit Message" area if a draft exists.

if 'input_draft' in st.session_state and st.session_state.input_draft:
    st.info("✏️ **Edit your message:**")
    
    # Multiline text area for editing
    edited_text = st.text_area(
        "Edit message", 
        value=st.session_state.input_draft, 
        height=100, 
        key="voice_edit_box",
        label_visibility="collapsed"
    )
    
    col_send, col_cancel = st.columns([1, 4])
    with col_send:
        if st.button("🚀 Send", type="primary", width="stretch"):
            # Send the EDITED text
            user_input = edited_text
            # Clear draft
            del st.session_state.input_draft
            # Proceed to processing logic below...
            st.session_state.user_submitted_text = user_input
            st.rerun()
            
    with col_cancel:
        if st.button("❌ Cancel", width="stretch"):
            del st.session_state.input_draft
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
                import json
                import uuid
                from websockets.sync.client import connect
                
                # Prepare chat history (last 10 messages for context)
                history = []
                # Exclude the very last message which is the CURRENT user input
                history_list = st.session_state.chat_history[:-1] if len(st.session_state.chat_history) > 1 else []
                for msg in history_list[-10:]:
                    history.append({
                        "role": msg['role'],
                        "content": msg['content']
                    })
                
                # Setup Streamlit containers
                message_placeholder = st.empty()
                full_response = ""
                entities = {}
                context = {}
                
                try:
                    # Retrieve or create persistent WebSocket connection
                    if "ws_session_id" not in st.session_state:
                        st.session_state.ws_session_id = str(uuid.uuid4())
                        
                    if "ws_connection" not in st.session_state or st.session_state.ws_connection is None:
                        st.session_state.ws_connection = connect(f"{WS_BASE_URL}/ws/chat/{st.session_state.ws_session_id}")
                        
                    websocket = st.session_state.ws_connection
                    
                    # Try to send. If it fails (connection closed), reopen and retry.
                    try:
                        websocket.send(json.dumps({
                            "message": user_input,
                            "patient_id": patient_id,
                            "chat_history": history
                        }))
                    except Exception:
                        st.session_state.ws_connection = connect(f"{WS_BASE_URL}/ws/chat/{st.session_state.ws_session_id}")
                        websocket = st.session_state.ws_connection
                        websocket.send(json.dumps({
                            "message": user_input,
                            "patient_id": patient_id,
                            "chat_history": history
                        }))
                    
                    while True:
                        response_data = websocket.recv()
                        result = json.loads(response_data)
                        
                        if result["type"] == "metadata":
                            entities = result.get("entities", {})
                            context = result.get("context", {})
                        
                        elif result["type"] == "content":
                            full_response += result.get("chunk", "")
                            message_placeholder.markdown(full_response + "▌")
                            
                        elif result["type"] == "error":
                            st.error(result.get("message"))
                            full_response += f" Error: {result.get('error')}"
                            break
                            
                        elif result["type"] == "end":
                            break
                except Exception as e:
                    st.error(f"Connection error: {e}")
                    full_response = "Sorry, I could not connect to the server."
                
                # Final markdown without the cursor
                message_placeholder.markdown(full_response)
                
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
                if full_response:
                    SessionManager.add_chat_message(
                        'assistant',
                        full_response,
                        metadata={
                            'entities': entities,
                            'context': context
                        }
                    )
                    
    st.rerun()

# Sidebar - Quick actions
with st.sidebar:
    st.subheader("Quick Actions")
    
    if st.button("Log Symptom", width="stretch"):
        st.session_state.quick_action = 'log_symptom'
    
    if st.button("Log Medication", width="stretch"):
        st.session_state.quick_action = 'log_medication'
    
    st.markdown("---")
    if st.button("Clear Chat", type="primary", width="stretch"):
        SessionManager.clear_chat()
        st.rerun()
    
    st.markdown("---")
    
    st.subheader("Suggested Prompts")
    
    if "dynamic_suggestions" not in st.session_state or st.session_state.get("dyanmic_suggestions_patient_id") != patient_id:
        # Base suggestions that apply universally to completely new or empty profiles
        suggs = [
            "I'm feeling dizzy", 
            "Having a severe headache", 
            "I'd like to log a new symptom",
            "I've taken all my pills today",
            "Could you summarize my health profile?"
        ]
        try:
            # 1. Pull active medications and add prompts
            meds = api_client.get_medications(patient_id)
            if meds:
                import random
                active_meds = [m.get("name") for m in meds if m.get("name")]
                if active_meds:
                    random.shuffle(active_meds)
                    med_name = active_meds[0]
                    suggs.append(f"Took my {med_name}")
                    suggs.append(f"Forgot my {med_name} last night")
                    if len(active_meds) > 1:
                        suggs.append(f"Am I supposed to feel sleepy from {active_meds[1]}?")
            
            # 2. Pull diagnoses to add condition check-ins
            patient = api_client.get_patient(patient_id)
            if patient and patient.get("conditions"):
                for cond in patient["conditions"]:
                    c_name = cond.get("name", "").lower()
                    if "hypertension" in c_name or "blood pressure" in c_name:
                        suggs.append("Blood pressure reading: 135/85")
                    elif "diabetes" in c_name:
                        suggs.append("Blood sugar reading is ___")
        except Exception:
            pass
        
        # Deduplicate and randomly select 5
        import random
        unique_suggs = list(set(suggs))
        random.shuffle(unique_suggs)
        st.session_state.dynamic_suggestions = unique_suggs[:5]
        st.session_state.dyanmic_suggestions_patient_id = patient_id
        
    suggestions = st.session_state.dynamic_suggestions
    
    for suggestion in suggestions:
        if st.button(f"💬 {suggestion}", key=f"sug_{suggestion}"):
            # Push into input draft so the user can review and edit it
            st.session_state.input_draft = suggestion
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
