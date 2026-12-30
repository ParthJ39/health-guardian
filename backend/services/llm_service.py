"""
LLM service for Family Health Guardian, backed by the OpenAI Responses API.

Used for entity extraction, chat replies, prescription reading and report
summaries. Clinical decisions (alerts, side-effect matching) are not made here.
"""

import base64
import json
import logging
from typing import Any, AsyncIterator, Dict, List, Literal, Optional

from openai import AsyncOpenAI
from pydantic import BaseModel

from backend.agents.prompts.system_prompts import GUARDIAN_SYSTEM_INSTRUCTION
from backend.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

UNAVAILABLE_MESSAGE = "I apologize, but I'm having trouble generating a response right now. Please try again."
HISTORY_LIMIT = 20


# ==================== STRUCTURED OUTPUT SCHEMAS ====================

class ExtractedSymptom(BaseModel):
    name: str
    severity: Literal["mild", "moderate", "severe", "critical"]
    context: str


class ExtractedMedication(BaseModel):
    name: str
    action: Literal["taking", "took", "missed", "forgot", "mentioned"]


class ExtractedEvent(BaseModel):
    type: Literal["doctor_visit", "measurement", "note", "question"]
    description: str


class ExtractedEntities(BaseModel):
    symptoms: List[ExtractedSymptom]
    medications: List[ExtractedMedication]
    events: List[ExtractedEvent]
    timestamp_mentioned: bool


class PrescriptionData(BaseModel):
    medication_name: Optional[str]
    generic_name: Optional[str]
    dosage: Optional[str]
    frequency: Optional[str]
    quantity: Optional[str]
    refills: Optional[int]
    prescribing_doctor: Optional[str]
    pharmacy: Optional[str]
    notes: Optional[str]


EXTRACTION_INSTRUCTIONS = """
Extract health entities from the user's message. The message may be in any language
or mix of languages (for example Hindi in Latin script).

- Only extract what the user reports. Do not infer symptoms or diagnoses.
- Write symptom names in plain English, lower case (for example "dizziness").
- Keep medication names as the user wrote them.
- severity: use the user's wording. If none is given, use "moderate".
- context: when or how it happened, or an empty string.
- Do not extract symptoms the user says they do not have.
"""

PRESCRIPTION_INSTRUCTIONS = """
Read this prescription image. Use null for any field that is missing or not clearly
legible. Never guess a medication name or dosage.
"""

SUMMARY_INSTRUCTIONS = """
Summarise a patient's logged health data for their doctor, in under 200 words:
key observations, patterns, and points to discuss. Use only the data given. Do not
diagnose or recommend treatment changes. If there is little data, say so.
"""


class LLMService:
    """Service for interacting with the OpenAI API."""

    def __init__(self):
        if not settings.openai_api_key or not settings.openai_model:
            raise RuntimeError("Set OPENAI_API_KEY and OPENAI_MODEL in .env")
        self.client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=60)
        self.model = settings.openai_model
        # store=False: do not keep health text in OpenAI's response storage.
        self.options = {
            "model": self.model,
            "store": False,
            "reasoning": {"effort": "low"},
        }
        logger.info(f"OpenAI service initialized with model: {self.model}")

    async def extract_entities(self, text: str) -> Dict[str, Any]:
        """Extract symptoms, medications and events from a message.

        Raises if the API call fails, so callers can tell "nothing reported"
        apart from "could not read the message".
        """
        response = await self.client.responses.parse(
            instructions=EXTRACTION_INSTRUCTIONS,
            input=text,
            text_format=ExtractedEntities,
            **self.options,
        )
        if response.output_parsed is None:
            raise ValueError("Model returned no structured entities")
        return response.output_parsed.model_dump()

    async def process_image(self, image_bytes: bytes, mime_type: str = "image/jpeg") -> Dict[str, Any]:
        """Extract prescription details from an image. Raises on failure."""
        encoded = base64.b64encode(image_bytes).decode()
        response = await self.client.responses.parse(
            instructions=PRESCRIPTION_INSTRUCTIONS,
            input=[{
                "role": "user",
                "content": [{
                    "type": "input_image",
                    "image_url": f"data:{mime_type};base64,{encoded}",
                    "detail": "high",
                }],
            }],
            text_format=PrescriptionData,
            **self.options,
        )
        if response.output_parsed is None:
            raise ValueError("Model returned no prescription data")
        return response.output_parsed.model_dump()

    async def generate_response_stream(
        self,
        user_message: str,
        context: Dict[str, Any],
        system_instruction: Optional[str] = None,
        chat_history: Optional[list] = None,
    ) -> AsyncIterator[str]:
        """Stream a reply grounded in the knowledge graph context."""
        instructions = (
            f"{system_instruction or GUARDIAN_SYSTEM_INSTRUCTION}\n\n"
            f"Context from knowledge graph:\n{json.dumps(context, indent=2)}"
        )
        messages = [
            {
                "role": "user" if m.get("role") == "user" else "assistant",
                "content": m.get("content", ""),
            }
            for m in (chat_history or [])[-HISTORY_LIMIT:]
        ]
        messages.append({"role": "user", "content": user_message})

        try:
            async with self.client.responses.stream(
                instructions=instructions, input=messages, **self.options
            ) as stream:
                async for event in stream:
                    if event.type == "response.output_text.delta":
                        yield event.delta
        except Exception as e:
            logger.error(f"Stream generation error: {e}")
            yield UNAVAILABLE_MESSAGE

    async def generate_response(
        self,
        user_message: str,
        context: Dict[str, Any],
        system_instruction: Optional[str] = None,
        chat_history: Optional[list] = None,
    ) -> str:
        """Generate a complete reply (non-streaming callers)."""
        chunks = [
            chunk async for chunk in self.generate_response_stream(
                user_message, context, system_instruction, chat_history
            )
        ]
        return "".join(chunks).strip()

    async def generate_summary(self, data: List[Dict[str, Any]], summary_type: str) -> str:
        """Generate a short summary for reports."""
        try:
            response = await self.client.responses.create(
                instructions=SUMMARY_INSTRUCTIONS,
                input=f"Summary type: {summary_type}\nData: {json.dumps(data, indent=2)}",
                **self.options,
            )
            return response.output_text.strip()
        except Exception as e:
            logger.error(f"Summary generation error: {e}")
            return "Unable to generate summary at this time."


# Global service instance
_llm_service: Optional[LLMService] = None


def get_llm_service() -> LLMService:
    """Get or create the global LLM service instance."""
    global _llm_service
    if _llm_service is None:
        _llm_service = LLMService()
    return _llm_service
