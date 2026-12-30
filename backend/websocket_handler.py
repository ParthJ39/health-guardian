"""
WebSocket handler for Family Health Guardian chat interface.
Manages real-time chat connections between frontend and backend.
"""

from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict
import logging
import json
from backend.services.llm_service import get_llm_service
from backend.services.neo4j_service import get_neo4j_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections for chat sessions."""
    
    def __init__(self):
        """Initialize connection manager."""
        self.active_connections: Dict[str, WebSocket] = {}
        self.gemini_service = get_llm_service()
        self.neo4j_service = get_neo4j_service()
        logger.info("ConnectionManager initialized")
    
    async def connect(self, session_id: str, websocket: WebSocket):
        """Accept and store a new WebSocket connection.
        
        Args:
            session_id: Unique session identifier
            websocket: WebSocket connection
        """
        await websocket.accept()
        self.active_connections[session_id] = websocket
        logger.info(f"WebSocket connected: session_id={session_id}")
        
        # Send welcome message
        await self.send_message(session_id, {
            "type": "system",
            "message": "Connected to Family Health Guardian. How can I help you today?"
        })
    
    def disconnect(self, session_id: str):
        """Remove a WebSocket connection.
        
        Args:
            session_id: Session identifier to disconnect
        """
        if session_id in self.active_connections:
            del self.active_connections[session_id]
            logger.info(f"WebSocket disconnected: session_id={session_id}")
    
    async def send_message(self, session_id: str, message: dict):
        """Send a message to a specific session.
        
        Args:
            session_id: Target session identifier
            message: Message dictionary to send
        """
        websocket = self.active_connections.get(session_id)
        if websocket:
            try:
                await websocket.send_json(message)
                logger.debug(f"Message sent to {session_id}: {message.get('type', 'unknown')}")
            except Exception as e:
                logger.error(f"Error sending message to {session_id}: {e}")
                self.disconnect(session_id)
    
    async def process_chat_message(self, session_id: str, data: dict) -> dict:
        """Process incoming chat message and generate response.
        
        Args:
            session_id: Session identifier
            data: Message data containing user input and patient_id
            
        Returns:
            Response dictionary
        """
        try:
            user_message = data.get("message", "")
            patient_id = data.get("patient_id", "PAT001")  # Default patient
            
            logger.info(f"Processing message from {session_id}: {user_message[:50]}...")
            
            # Use Guardian Agent to process the message
            from backend.agents.guardian_agent import get_guardian_agent
            agent = get_guardian_agent()
            
            result = await agent.process_message(user_message, patient_id)
            
            # Format response for WebSocket client
            return {
                "type": "assistant",
                "message": result.get('message', 'I processed your message.'),
                "entities": result.get('entities', {}),
                "logged": result.get('logged', []),
                "context": result.get('context', {}),
                "status": result.get('status', 'success')
            }
            
        except Exception as e:
            logger.error(f"Error processing chat message: {e}")
            return {
                "type": "error",
                "message": "I encountered an error processing your message. Please try again.",
                "error": str(e)
            }

    async def process_chat_message_stream(self, session_id: str, data: dict):
        """Process incoming chat message and stream response chunks.
        
        Args:
            session_id: Session identifier
            data: Message data containing user input and patient_id
            
        Yields:
            Response dictionary chunks
        """
        try:
            user_message = data.get("message", "")
            patient_id = data.get("patient_id", "PAT001")
            chat_history = data.get("chat_history", [])
            
            logger.info(f"Stream processing message from {session_id}: {user_message[:50]}...")
            
            from backend.agents.guardian_agent import get_guardian_agent
            agent = get_guardian_agent()
            
            async for chunk_info in agent.process_message_stream(user_message, patient_id, chat_history):
                if chunk_info["type"] == "metadata":
                    yield {
                        "type": "metadata",
                        "status": chunk_info["data"]["status"],
                        "entities": chunk_info["data"]["entities"],
                        "logged": chunk_info["data"]["logged"],
                        "context": chunk_info["data"]["context"]
                    }
                elif chunk_info["type"] == "content":
                    yield {
                        "type": "content",
                        "chunk": chunk_info["data"]
                    }
                elif chunk_info["type"] == "error":
                    yield {
                        "type": "error",
                        "message": chunk_info["data"].get("message", "Error"),
                        "error": str(chunk_info["data"])
                    }
                    
        except Exception as e:
            logger.error(f"Error stream processing chat message: {e}")
            yield {
                "type": "error",
                "message": "I encountered an error processing your message. Please try again.",
                "error": str(e)
            }


# Global connection manager instance
manager = ConnectionManager()


def get_connection_manager() -> ConnectionManager:
    """Get the global connection manager instance.
    
    Returns:
        ConnectionManager instance
    """
    return manager
