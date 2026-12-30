"""
FastAPI main application for Family Health Guardian.
Defines all REST API endpoints and WebSocket connections.
"""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException, UploadFile, File, Depends, Form
from fastapi.middleware.cors import CORSMiddleware
from typing import Optional, List
import logging
from datetime import datetime

from backend.config import get_settings
from backend.websocket_handler import get_connection_manager
from backend.services.llm_service import get_llm_service
from backend.services.neo4j_service import get_neo4j_service
from backend.models.patient import Patient, PatientUpdate, Condition
from backend.models.medication import Medication, MedicationCreate, MedicationAdherence
from backend.models.symptom import Symptom, SymptomCreate, SymptomQuery
from backend.models.event import Event, EventCreate, MedicationEvent, DoctorVisitEvent

# Import chat router
from backend.api.chat import router as chat_router
from backend.api.crud import router as crud_router

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize settings
settings = get_settings()

# Create FastAPI app
app = FastAPI(
    title="Family Health Guardian API",
    description="Backend API for intelligent health monitoring with OpenAI and Neo4j",
    version="1.0.0"
)

# Configure CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify actual origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(chat_router, prefix="/api", tags=["chat"])
app.include_router(crud_router, prefix="/api", tags=["crud"])

# Initialize services
connection_manager = get_connection_manager()
llm_service = get_llm_service()
neo4j_service = get_neo4j_service()


# ==================== HEALTH CHECK ====================

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "healthy",
        "service": "Family Health Guardian API",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "message": "Welcome to Family Health Guardian API",
        "docs": "/docs",
        "health": "/health"
    }


# ==================== WEBSOCKET ENDPOINT ====================

@app.websocket("/ws/chat/{session_id}")
async def websocket_endpoint(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time chat.
    
    Args:
        websocket: WebSocket connection
        session_id: Unique session identifier
    """
    await connection_manager.connect(session_id, websocket)
    
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            logger.info(f"Received message from {session_id}: {data.get('type', 'unknown')}")
            
            # Process message and stream response chunks back to client
            async for chunk in connection_manager.process_chat_message_stream(session_id, data):
                await connection_manager.send_message(session_id, chunk)
            
            # Send an end marker so frontend knows it's fully done responding
            await connection_manager.send_message(session_id, {"type": "end"})
            
    except WebSocketDisconnect:
        connection_manager.disconnect(session_id)
        logger.info(f"Client {session_id} disconnected")
    except Exception as e:
        logger.error(f"WebSocket error for {session_id}: {e}")
        connection_manager.disconnect(session_id)


# ==================== VOICE ENDPOINT ====================

@app.post("/api/transcribe")
async def transcribe_audio(file: UploadFile = File(...)):
    """Transcribe audio without processing.
    
    Returns:
        {"text": "transcription"}
    """
    from backend.utils.audio_transcriber import AudioTranscriber
    
    try:
        audio_bytes = await file.read()
        text = AudioTranscriber.transcribe_audio(audio_bytes)
        
        if not text:
            raise HTTPException(status_code=400, detail="Could not transcribe audio")
            
        return {"text": text}
            
    except Exception as e:
        logger.error(f"Transcription error: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/chat/voice")
async def chat_voice(
    patient_id: str,
    file: UploadFile = File(...),
    chat_history: str = Form(None)  # JSON string
):
    """Handle voice messages.
    
    1. Transcribe audio
    2. Process as text message
    3. Return response
    """
    from backend.utils.audio_transcriber import AudioTranscriber
    from backend.agents.guardian_agent import get_guardian_agent
    import json
    
    # 1. Transcribe
    try:
        audio_bytes = await file.read()
        transcribed_text = AudioTranscriber.transcribe_audio(audio_bytes)
        
        if not transcribed_text:
            raise HTTPException(status_code=400, detail="Could not understand audio")
            
    except Exception as e:
        logger.error(f"Transcription failed: {e}")
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")
    
    # 2. Process message
    agent = get_guardian_agent()
    
    # Parse chat history if provided
    history_list = []
    if chat_history:
        try:
            history_list = json.loads(chat_history)
        except:
            pass
            
    # Use agent to process the transcribed text
    result = await agent.process_message(
        user_message=transcribed_text,
        patient_id=patient_id,
        chat_history=history_list
    )
    
    # Return standard response format + transcription
    result['transcription'] = transcribed_text
    return result


# ==================== PATIENT ENDPOINTS ====================

@app.get("/api/patients")
async def get_all_patients():
    """Get all patients list.
    
    Returns:
        List of patients
    """
    patients = neo4j_service.get_all_patients()
    return {"patients": patients}



@app.get("/api/patient/{patient_id}")
async def get_patient(patient_id: str):
    """Get patient information.
    
    Args:
        patient_id: Patient identifier
        
    Returns:
        Patient data
    """
    patient = neo4j_service.get_patient(patient_id)
    logger.info(f"----------------->\n{patient}")
    
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    return patient


@app.put("/api/patient/{patient_id}")
async def update_patient(patient_id: str, patient_update: PatientUpdate):
    """Update patient information.
    
    Args:
        patient_id: Patient identifier
        patient_update: Updated patient data
        
    Returns:
        Success message
    """
    # For now, return success. Full implementation would update Neo4j
    return {
        "status": "success",
        "message": f"Patient {patient_id} updated",
        "data": patient_update.dict(exclude_none=True)
    }


@app.post("/api/patient")
async def create_patient(patient: Patient):
    """Create a new patient.
    
    Args:
        patient: Patient data
        
    Returns:
        Created patient
    """
    created_patient = neo4j_service.create_patient(patient.dict())
    return created_patient


# ==================== MEDICATION ENDPOINTS ====================

@app.get("/api/patient/{patient_id}/medications")
async def get_medications(patient_id: str):
    """Get all medications for a patient.
    
    Args:
        patient_id: Patient identifier
        
    Returns:
        List of medications
    """
    medications = neo4j_service.get_medications(patient_id)
    return {"patient_id": patient_id, "medications": medications}


@app.post("/api/patient/{patient_id}/medications")
async def add_medication(patient_id: str, medication: MedicationCreate):
    """Add a new medication to patient's regimen.
    
    Args:
        patient_id: Patient identifier
        medication: Medication data
        
    Returns:
        Created medication
    """
    medication_data = medication.dict()
    medication_data.pop('patient_id', None)  # Remove if exists
    
    created_med = neo4j_service.add_medication(patient_id, medication_data)
    return {"status": "success", "medication": created_med}


@app.get("/api/medication/{medication_name}/side-effects")
async def get_side_effects(medication_name: str):
    """Get known side effects for a medication.
    
    Args:
        medication_name: Medication name
        
    Returns:
        List of side effects
    """
    side_effects = neo4j_service.get_side_effects(medication_name)
    return {
        "medication": medication_name,
        "side_effects": side_effects
    }


@app.get("/api/medication/interactions")
async def check_interactions(med1: str, med2: str):
    """Check for drug interactions between two medications.
    
    Args:
        med1: First medication name
        med2: Second medication name
        
    Returns:
        Interaction information
    """
    interaction = neo4j_service.check_interactions(med1, med2)
    
    if interaction:
        return interaction
    else:
        return {
            "medications": [med1, med2],
            "interaction": "No known interaction",
            "severity": "none"
        }


# ==================== SYMPTOM ENDPOINTS ====================

@app.post("/api/patient/{patient_id}/symptoms")
async def log_symptom(patient_id: str, symptom: SymptomCreate):
    """Log a new symptom for a patient.
    
    Args:
        patient_id: Patient identifier
        symptom: Symptom data
        
    Returns:
        Created symptom
    """
    symptom_data = {k: v for k, v in symptom.dict().items() if v is not None}
    symptom_data.pop('patient_id', None)
    
    logged_symptom = neo4j_service.log_symptom(patient_id, symptom_data)
    return {"status": "success", "symptom": logged_symptom}


@app.get("/api/patient/{patient_id}/symptoms")
async def get_symptoms(
    patient_id: str,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get patient symptoms within date range.
    
    Args:
        patient_id: Patient identifier
        start_date: Start date (ISO format)
        end_date: End date (ISO format)
        
    Returns:
        List of symptoms
    """
    symptoms = neo4j_service.get_symptoms(patient_id, start_date, end_date)
    return {
        "patient_id": patient_id,
        "symptoms": symptoms,
        "count": len(symptoms)
    }


# ==================== EVENT ENDPOINTS ====================

@app.post("/api/patient/{patient_id}/events")
async def log_event(patient_id: str, event: EventCreate):
    """Log a general health event.
    
    Args:
        patient_id: Patient identifier
        event: Event data
        
    Returns:
        Created event
    """
    event_data = {k: v for k, v in event.dict().items() if v is not None}
    event_data.pop('patient_id', None)
    
    logged_event = neo4j_service.log_event(patient_id, event_data)
    return {"status": "success", "event": logged_event}


@app.get("/api/patient/{patient_id}/timeline")
async def get_timeline(patient_id: str, days: int = 30):
    """Get patient timeline of all events and symptoms.
    
    Args:
        patient_id: Patient identifier
        days: Number of days to look back
        
    Returns:
        Timeline data
    """
    timeline = neo4j_service.get_patient_timeline(patient_id, days)
    return {
        "patient_id": patient_id,
        "timeline": timeline,
        "count": len(timeline)
    }


# ==================== UPLOAD ENDPOINT ====================

@app.post("/api/upload/prescription")
async def upload_prescription(file: UploadFile = File(...)):
    """Upload and process a prescription image.
    
    Args:
        file: Uploaded image file
        
    Returns:
        Extracted prescription data
    """
    # Validate file type
    if not file.content_type.startswith("image/"):
        raise HTTPException(status_code=400, detail="File must be an image")
    
    # Read file bytes
    image_bytes = await file.read()
    
    # Process with LLM
    try:
        prescription_data = await llm_service.process_image(image_bytes, file.content_type)
    except Exception as e:
        logger.error(f"Prescription reading failed: {e}")
        raise HTTPException(status_code=502, detail="Could not read the prescription image")
    
    return {
        "status": "success",
        "filename": file.filename,
        "prescription_data": prescription_data
    }


# ==================== REPORT ENDPOINT ====================

@app.post("/api/report/generate")
async def generate_report(patient_id: str, start_date: str, end_date: str, format: str = "json"):
    """Generate a comprehensive report for a patient.
    
    Args:
        patient_id: Patient identifier
        start_date: Report start date
        end_date: Report end date
        format: Output format - "json" or "pdf"
        
    Returns:
        Report in requested format
    """
    from fastapi.responses import Response
    
    # Get patient data
    patient = neo4j_service.get_patient(patient_id)
    if not patient:
        raise HTTPException(status_code=404, detail="Patient not found")
    
    medications = neo4j_service.get_medications(patient_id)
    symptoms = neo4j_service.get_symptoms(patient_id, start_date, end_date)
    timeline = neo4j_service.get_patient_timeline(patient_id, 30)
    
    # Generate AI summary
    summary = await llm_service.generate_summary(symptoms, "symptom_analysis")
    
    if format == "pdf":
        # Generate PDF report
        from backend.utils.pdf_generator import HealthReportGenerator
        
        generator = HealthReportGenerator()
        pdf_bytes =generator.generate_report(
            patient=patient,
            medications=medications,
            symptoms=symptoms,
            timeline=timeline,
            start_date=start_date,
            end_date=end_date
        )
        
        # Return PDF as download
        return Response(
            content=pdf_bytes,
            media_type="application/pdf",
            headers={
                "Content-Disposition": f"attachment; filename=health_report_{patient_id}_{datetime.now().strftime('%Y%m%d')}.pdf"
            }
        )
    else:
        # Return JSON format
        return {
            "status": "success",
            "message": "Report data compiled",
            "patient": patient,
            "medications": medications,
            "symptoms": symptoms,
            "timeline": timeline,
            "ai_summary": summary
        }


# ==================== STARTUP/SHUTDOWN EVENTS ====================

@app.on_event("startup")
async def startup_event():
    """Application startup event."""
    logger.info("=" * 50)
    logger.info("Family Health Guardian API Starting")
    logger.info(f"Environment: {'Development' if settings.debug_mode else 'Production'}")
    logger.info(f"OpenAI Model: {settings.openai_model}")
    logger.info(f"Neo4j URI: {settings.neo4j_uri}")
    logger.info("=" * 50)


@app.on_event("shutdown")
async def shutdown_event():
    """Application shutdown event."""
    logger.info("Shutting down Family Health Guardian API")
    neo4j_service.close()
    logger.info("Neo4j connection closed")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        app,
        host=settings.api_host,
        port=settings.api_port,
        log_level="info"
    )
