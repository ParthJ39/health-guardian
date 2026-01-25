"""
WebSocket client for Streamlit to connect to Guardian Agent chat.
"""

import asyncio
import json
import websockets
import streamlit as st
from typing import Optional, Dict, Any


class ChatWebSocketClient:
    """WebSocket client for real-time chat with Guardian Agent."""
    
    def __init__(self, ws_url: str = "ws://localhost:8000/ws/chat"):
        """Initialize WebSocket client.
        
        Args:
            ws_url: WebSocket server URL
        """
        self.ws_url = ws_url
        self.websocket = None
        self.session_id = None
    
    async def connect(self, session_id: str) -> bool:
        """Connect to WebSocket server.
        
        Args:
            session_id: Unique session identifier
            
        Returns:
            True if connected successfully
        """
        try:
            url = f"{self.ws_url}/{session_id}"
            self.websocket = await websockets.connect(url)
            self.session_id = session_id
            return True
        except Exception as e:
            st.error(f"WebSocket connection failed: {e}")
            return False
    
    async def send_message(self, message: str, patient_id: str = "PAT001") -> Optional[Dict[str, Any]]:
        """Send message and receive response.
        
        Args:
            message: User message
            patient_id: Patient identifier
            
        Returns:
            Response dictionary from Guardian Agent
        """
        if not self.websocket:
            st.error("Not connected to WebSocket")
            return None
        
        try:
            # Send message
            payload = {
                "type": "chat",
                "message": message,
                "patient_id": patient_id
            }
            await self.websocket.send(json.dumps(payload))
            
            # Receive response
            response_data = await self.websocket.recv()
            response = json.loads(response_data)
            
            return response
            
        except Exception as e:
            st.error(f"Error sending message: {e}")
            return None
    
    async def disconnect(self):
        """Disconnect from WebSocket server."""
        if self.websocket:
            await self.websocket.close()
            self.websocket = None
            self.session_id = None


def get_websocket_client() -> ChatWebSocketClient:
    """Get or create WebSocket client.
    
    Returns:
        ChatWebSocketClient instance
    """
    if 'ws_client' not in st.session_state:
        st.session_state.ws_client = ChatWebSocketClient()
    return st.session_state.ws_client


async def send_chat_message(message: str, patient_id: str = "PAT001") -> Optional[Dict[str, Any]]:
    """Helper function to send a chat message via WebSocket.
    
    Args:
        message: User message
        patient_id: Patient identifier
        
    Returns:
        Response from Guardian Agent
    """
    import uuid
    
    client = get_websocket_client()
    
    # Generate session ID if not exists
    if 'session_id' not in st.session_state:
        st.session_state.session_id = str(uuid.uuid4())
    
    # Connect if not connected
    if not client.websocket:
        connected = await client.connect(st.session_state.session_id)
        if not connected:
            return {
                "type": "error",
                "message": "Failed to connect to chat server"
            }
    
    # Send message
    response = await client.send_message(message, patient_id)
    return response
