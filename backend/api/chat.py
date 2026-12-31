"""
Chat endpoint for Guardian Agent.
Simple REST API wrapper around the Guardian Agent.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Dict, Any
import logging

logger = logging.getLogger(__name__)

router = APIRouter()


class ChatRequest(BaseModel):
    """Chat message request."""
    message: str
    patient_id: str = "PAT001"
    chat_history: list = []  # Previous messages for context
    logged_by: str = ""


class ChatResponse(BaseModel):
    """Chat message response."""
    status: str
    message: str
    entities: Dict[str, Any] = {}
    logged: list = []
    unclear: list = []
    unknown: list = []
    message_id: str | None = None
    context: Dict[str, Any] = {}


@router.post("/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Process chat message through Guardian Agent.
    
    Args:
        request: Chat request with message and patient_id
        
    Returns:
        Guardian Agent response
    """
    try:
        from backend.agents.guardian_agent import get_guardian_agent
        
        logger.info(f"Processing chat: {len(request.message)} characters")
        
        # Get Guardian Agent
        agent = get_guardian_agent()
        
        # Process message
        result = await agent.process_message(
            user_message=request.message,
            patient_id=request.patient_id,
            chat_history=request.chat_history,
            logged_by=request.logged_by
        )
        
        logger.info("Chat processed successfully")
        
        return ChatResponse(**result)
        
    except Exception as e:
        logger.exception("Error in chat endpoint")
        raise HTTPException(status_code=500, detail="Could not process the message") from e
