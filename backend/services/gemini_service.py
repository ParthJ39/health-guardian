"""
Gemini API service for Family Health Guardian.
Handles all interactions with Google's Gemini API for entity extraction,
audio transcription, image processing, and response generation.
"""

import google.generativeai as genai
from typing import Dict, Any, Optional, List
import json
import logging
from backend.config import get_settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize settings
settings = get_settings()


class GeminiService:
    """Service for interacting with Google Gemini API."""
    
    def __init__(self):
        """Initialize Gemini service with API key from settings."""
        genai.configure(api_key=settings.google_api_key)
        self.model = genai.GenerativeModel(settings.gemini_model)
        logger.info(f"Gemini service initialized with model: {settings.gemini_model}")
    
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
            "timestamp_mentioned": false
        }}
        
        Examples:
        "I'm feeling dizzy after taking my pill" -> 
        {{"symptoms": [{{"name": "dizziness", "severity": "moderate", "context": "after medication"}}], "medications": [{{"name": "pill", "action": "took"}}], "events": [], "timestamp_mentioned": false}}
        
        "Forgot my Metformin last night" ->
        {{"symptoms": [], "medications": [{{"name": "Metformin", "action": "forgot"}}], "events": [], "timestamp_mentioned": true}}
        """
        
        try:
            response = self.model.generate_content(prompt)
            result_text = response.text.strip()
            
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
            return {"symptoms": [], "medications": [], "events": [], "timestamp_mentioned": false}
        except Exception as e:
            logger.error(f"Entity extraction error: {e}")
            return {"symptoms": [], "medications": [], "events": [], "timestamp_mentioned": false}
    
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
                        "parts": [msg.get("content", "")]
                    })
                
                # Add current message
                full_message = f"Context: {context_info}\n\nUser: {user_message}"
                conversation.append({
                    "role": "user",
                    "parts": [full_message]
                })
                
                # Generate with history
                response = self.model.generate_content(
                    conversation,
                    generation_config=genai.GenerationConfig(temperature=0.7)
                )
            else:
                # First message - simpler format
                full_message = f"{default_instruction}\n\nContext: {context_info}\n\nUser: {user_message}"
                
                response = self.model.generate_content(
                    full_message,
                    generation_config=genai.GenerationConfig(temperature=0.7)
                )
            
            response_text = response.text.strip()
            logger.info(f"Generated response: {response_text[:100]}...")
            return response_text
            
        except Exception as e:
            logger.error(f"Response generation error: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return "I apologize, but I'm having trouble generating a response right now. Please try again."
    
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
_gemini_service: Optional[GeminiService] = None


def get_gemini_service() -> GeminiService:
    """Get or create the global Gemini service instance.
    
    Returns:
        GeminiService instance
    """
    global _gemini_service
    if _gemini_service is None:
        _gemini_service = GeminiService()
    return _gemini_service
