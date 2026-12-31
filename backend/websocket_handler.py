"""
WebSocket handler for Family Health Guardian chat interface.
Manages real-time chat connections between frontend and backend.
"""

from fastapi import WebSocket, WebSocketDisconnect
from typing import Dict
import logging
import json
from backend.services.neo4j_service import get_neo4j_service

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


class ConnectionManager:
    """Manages WebSocket connections for chat sessions."""
    
    def __init__(self):
        """Initialize connection manager."""
        self.active_connections: Dict[str, WebSocket] = {}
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
            logged_by = data.get("logged_by", "")
            
            logger.info(f"Stream processing message from {session_id}: {len(user_message)} characters")
            
            from backend.agents.guardian_agent import get_guardian_agent
            agent = get_guardian_agent()
            
            async for chunk_info in agent.process_message_stream(user_message, patient_id, chat_history, logged_by):
                if chunk_info["type"] in ("metadata", "urgent", "notice"):
                    yield {"type": chunk_info["type"], **chunk_info["data"]}
                elif chunk_info["type"] == "content":
                    yield {
                        "type": "content",
                        "chunk": chunk_info["data"]
                    }
                    
        except Exception as e:
            logger.error(f"Error stream processing chat message: {e}")
            yield {
                "type": "error",
                "message": "Something went wrong, so this may not have been saved. Please check the care feed, then try again."
            }


# Global connection manager instance
manager = ConnectionManager()


def get_connection_manager() -> ConnectionManager:
    """Get the global connection manager instance.
    
    Returns:
        ConnectionManager instance
    """
    return manager
