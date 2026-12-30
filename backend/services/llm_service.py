"""
Gemini API service for Family Health Guardian.
Handles all interactions with Google's Gemini API for entity extraction,
audio transcription, image processing, and response generation.
"""

from typing import Dict, Any, Optional, List
import json
import logging
import requests
import httpx
from backend.config import get_settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize settings
settings = get_settings()


class LLMService:
    """Service for interacting with local Ollama API."""
    
    def __init__(self):
        self.ollama_url = settings.ollama_url 
        self.model = settings.ollama_model
        self.temperature = settings.agent_temperature
        logger.info(f"Ollama service initialized with model: {settings.ollama_model}")


    def _generate_chat_completion(self, prompt: str, system: str = "") -> str:
        """Helper to call Ollama chat API for single-turn tasks (like extraction)."""
        messages = []
        if system:
            messages.append({"role": "system", "content": system})
            
        messages.append({"role": "user", "content": prompt})
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": self.temperature
            }
        }
        
        try:
            response = requests.post(self.ollama_url, json=payload)
            response.raise_for_status()
            
            # Extract content from the chat response format
            response_json = response.json()
            return response_json.get("message", {}).get("content", "").strip()
        except Exception as e:
            logger.error(f"Ollama API error: {e}")
            raise e

    
    async def extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract structured entities from natural language text.
        
        Args:
            text: User input text
            
        Returns:
            Dictionary containing extracted entities (symptoms, medications, events)
        """
        prompt = f"""
        Extract the following entities from the user's message. Return ONLY valid JSON.
        
        Entities to extract:
        - symptoms: Array of objects with {{name, severity (mild/moderate/severe), context}}
        - medications: Array of objects with {{name, action (taking/took/missed/forgot)}}
        - events: Array of objects with {{type, description}}
        - timestamp_mentioned: Boolean - if user mentioned a specific time
        
        User message: "{text}"
        
        Return format:
        {{
            "symptoms": [],
            "medications": [],
            "events": [],
            "timestamp_mentioned": False
        }}
        
        Examples:
        "I'm feeling dizzy after taking my pill" -> 
        {{"symptoms": [{{"name": "dizziness", "severity": "moderate", "context": "after medication"}}], "medications": [{{"name": "pill", "action": "took"}}], "events": [], "timestamp_mentioned": false}}
        
        "Forgot my Metformin last night" ->
        {{"symptoms": [], "medications": [{{"name": "Metformin", "action": "forgot"}}], "events": [], "timestamp_mentioned": true}}
        """
        try:
            # response = self.model.generate_content(prompt)
            result_text = self._generate_chat_completion(prompt)
            logger.info(f"Ollama response for entity extraction: {result_text}")
            # result_text = response.json().get("message", {}).get("content", "").strip()
            
            # Clean markdown code blocks if present
            if result_text.startswith("```json"):
                result_text = result_text[7:]
            if result_text.startswith("```"):
                result_text = result_text[3:]
            if result_text.endswith("```"):
                result_text = result_text[:-3]
            
            result = json.loads(result_text.strip())
            logger.info(f"Extracted entities: {result}")
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse Gemini response as JSON: {e}, Response: {response.text}")
            return {"symptoms": [], "medications": [], "events": [], "timestamp_mentioned": False}
        except Exception as e:
            logger.error(f"Entity extraction error: {e}")
            return {"symptoms": [], "medications": [], "events": [], "timestamp_mentioned": False}
    
    async def process_audio(self, audio_bytes: bytes, mime_type: str = "audio/wav") -> str:
        """Convert audio to text using Gemini.
        
        Args:
            audio_bytes: Audio file bytes
            mime_type: MIME type of audio file
            
        Returns:
            Transcribed text
        """
        try:
            # Upload audio file
            audio_file = genai.upload_file(audio_bytes, mime_type=mime_type)
            
            # Generate transcription
            prompt = "Transcribe this audio to text. Return only the transcription, no additional commentary."
            response = self.model.generate_content([prompt, audio_file])
            
            transcription = response.text.strip()
            logger.info(f"Audio transcribed: {transcription[:100]}...")
            return transcription
            
        except Exception as e:
            logger.error(f"Audio processing error: {e}")
            return ""
    
    async def process_image(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> Dict[str, Any]:
        """Extract prescription information from image using Gemini Vision.
        
        Args:
            image_bytes: Image file bytes
            mime_type: MIME type of image
            
        Returns:
            Dictionary with extracted prescription data
        """
        try:
            # For Gemini API, we need to use the proper image input format
            prompt = """
            Analyze this prescription image and extract the following information in JSON format:
            {{
                "medication_name": "string",
                "generic_name": "string",
                "dosage": "string",
                "frequency": "string",
                "quantity": "string",
                "refills": "number",
                "prescribing_doctor": "string",
                "pharmacy": "string",
                "notes": "string"
            }}
            
            If any field is not visible or unclear, use null for that field.
            Return ONLY the JSON, no additional text.
            """
            
            # Create image part
            import PIL.Image
            import io
            image = PIL.Image.open(io.BytesIO(image_bytes))
            
            response = self.model.generate_content([prompt, image])
            result_text = response.text.strip()
            
            # Clean markdown code blocks
            if result_text.startswith("```json"):
                result_text = result_text[7:]
            if result_text.startswith("```"):
                result_text = result_text[3:]
            if result_text.endswith("```"):
                result_text = result_text[:-3]
            
            result = json.loads(result_text.strip())
            logger.info(f"Extracted prescription data: {result}")
            return result
            
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse prescription image response: {e}")
            return {}
        except Exception as e:
            logger.error(f"Image processing error: {e}")
            return {}
    
    async def generate_response(
        self, 
        user_message: str, 
        context: Dict[str, Any], 
        system_instruction: Optional[str] = None,
        chat_history: list = []
        ) -> str:
        """Generate contextual response based on user message and graph data.
        
        Args:
            user_message: User's input message
            context: Context data from knowledge graph
            system_instruction: Optional system instruction override
            chat_history: Previous conversation messages for context
            
        Returns:
            Generated response text
        """

        default_instruction = """
        You are the Family Health Guardian, a helpful medical assistant.
        
        CRITICAL RULES:
        1. Be empathetic and patient-friendly
        2. Use the provided context from the knowledge graph
        3. NEVER diagnose conditions
        4. NEVER recommend stopping medications
        5. Suggest consulting a doctor for serious concerns
        6. Acknowledge logged information
        7. Be concise but informative
        
        Context from knowledge graph: {context}
        User message: {user_message}
        
        Provide a helpful, empathetic response.
        """
        
        try:
            # Build current message with context
            context_info = json.dumps(context, indent=2)
            
            # If we have chat history, build multi-turn conversation
            if chat_history:
                conversation = []
                
                # Add previous messages
                for msg in chat_history[-5:]:  # Last 5 messages only
                    role = "user" if msg.get("role") == "user" else "model"
                    conversation.append({
                        "role": role,
                        "content": msg.get("content", "")
                    })
                logger.info(f"Conversation: {conversation}")
                # Add current message
                full_message = f"Context: {context_info}\n\nUser: {user_message}"
                conversation.append({
                    "role": "user",
                    "content": full_message
                })
                
                payload = {
                    "model": self.model,
                    "messages": conversation,
                    "stream": False,
                    "Think": False,
                    "options": {
                        "temperature": self.temperature
                    }
                }
            
                # Generate with history
                response = requests.post(self.ollama_url, json=payload)
            else:
                # First message - simpler format
                full_message = f"{default_instruction}\n\nContext: {context_info}\n\nUser: {user_message}"
                
                payload = {
                    "model": self.model,
                    "messages": [{"role": "user", "content": full_message}],
                    "stream": False,
                    "Think": False,
                    "options": {
                        "temperature": self.temperature
                    }
                }
            
                response = requests.post(self.ollama_url, json=payload)
            
            response_text = response.json().get("message", {}).get("content", "").strip()
            logger.info(f"Generated response: {response_text[:100]}...")
            return response_text
            
        except Exception as e:
            logger.error(f"Response generation error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return "I apologize, but I'm having trouble generating a response right now. Please try again."

    async def generate_response_stream(
        self, 
        user_message: str, 
        context: Dict[str, Any], 
        system_instruction: Optional[str] = None,
        chat_history: list = []
    ):
        """Generate responses progressively and stream chunks."""
        default_instruction = """
        You are the Family Health Guardian, a helpful medical assistant.
        
        CRITICAL RULES:
        1. Be empathetic and patient-friendly
        2. Use the provided context from the knowledge graph
        3. NEVER diagnose conditions
        4. NEVER recommend stopping medications
        5. Suggest consulting a doctor for serious concerns
        6. Acknowledge logged information
        7. Be concise but informative
        """
        system_prompt = system_instruction or default_instruction
        context_info = json.dumps(context, indent=2)
        
        try:
            # Add the system instruction first
            messages = []
            if chat_history:
                messages.append({"role": "system", "content": f"{system_prompt}\n\nContext from KG: {context_info}"})
                for msg in chat_history[-20:]:  # Keep up to 20 past interactions
                    role = "user" if msg.get("role") == "user" else "assistant"
                    messages.append({"role": role, "content": msg.get("content", "")})
                messages.append({"role": "user", "content": user_message})
            else:
                messages.append({"role": "system", "content": f"{system_prompt}\n\nContext from KG: {context_info}"})
                messages.append({"role": "user", "content": user_message})
            
            logger.info(f"Ollama final payload messages:\n{json.dumps(messages, indent=2)}")
            
            payload = {
                "model": self.model,
                "messages": messages,
                "stream": True,
                "options": {
                    "temperature": self.temperature
                }
            }
            
            async with httpx.AsyncClient() as client:
                async with client.stream("POST", self.ollama_url, json=payload, timeout=120.0) as response:
                    response.raise_for_status()
                    async for line in response.aiter_lines():
                        if line:
                            data = json.loads(line)
                            yield data.get("message", {}).get("content", "")
                            
        except Exception as e:
            logger.error(f"Stream generation error: {e}")
            yield "I apologize, but I'm having trouble generating a response right now."
            
    def generate_summary(self, data: List[Dict[str, Any]], summary_type: str) -> str:
        """Generate a summary of data for reports.
        
        Args:
            data: List of data items to summarize
            summary_type: Type of summary ('symptom_analysis', 'medication_adherence', etc.)
            
        Returns:
            Summary text
        """
        prompt = f"""
        Generate a concise medical summary for a doctor's report.
        
        Summary type: {summary_type}
        Data: {json.dumps(data, indent=2)}
        
        Provide:
        1. Key observations
        2. Patterns or trends
        3. Potential concerns
        4. Recommendations for discussion with doctor
        
        Be professional and medical-appropriate.
        """
        
        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            logger.error(f"Summary generation error: {e}")
            return "Unable to generate summary at this time."


# Global service instance
_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get or create the global LLM service instance.
    
    Returns:
        LLMService instance
    """
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
