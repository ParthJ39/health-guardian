"""
Entity extraction tool for Guardian Agent.
Wraps the Gemini entity extraction service for use as an agent tool.
"""

from typing import Dict, Any, Optional
import logging
from backend.services.gemini_service import get_gemini_service

logger = logging.getLogger(__name__)


class EntityExtractor:
    """Tool for extracting structured entities from natural language."""
    
    def __init__(self):
        """Initialize entity extractor with Gemini service."""
        self.gemini = get_gemini_service()
        self.name = "extract_entities"
        self.description = "Extract structured medical entities (symptoms, medications, events) from natural language text"
    
    async def execute(self, text: str) -> Dict[str, Any]:
        """Extract entities from user input text.
        
        Args:
            text: User input text to analyze
            
        Returns:
            Dictionary with extracted entities
        """
        try:
            entities = await self.gemini.extract_entities(text)
            
            # Add success flag
            entities['success'] = True
            entities['original_text'] = text
            
            # Calculate urgency based on severity
            urgency = self._calculate_urgency(entities)
            entities['urgency'] = urgency
            
            logger.info(f"Extracted entities: {entities}")
            return entities
            
        except Exception as e:
            logger.error(f"Entity extraction error: {e}")
            return {
                "success": False,
                "error": str(e),
                "symptoms": [],
                "medications": [],
                "events": [],
                "urgency": "unknown"
            }
    
    def _calculate_urgency(self, entities: Dict[str, Any]) -> str:
        """Calculate urgency level based on extracted entities.
        
        Args:
            entities: Extracted entities dictionary
            
        Returns:
            Urgency level: 'low', 'medium', 'high', 'critical'
        """
        # Check for critical symptoms
        critical_symptoms = ['chest pain', 'difficulty breathing', 'severe bleeding', 'unconscious']
        high_symptoms = ['severe pain', 'high fever', 'confusion', 'severe dizziness']
        
        for symptom in entities.get('symptoms', []):
            symptom_name = symptom.get('name', '').lower()
            severity = symptom.get('severity', '').lower()
            
            # Check for critical keywords
            if any(critical in symptom_name for critical in critical_symptoms):
                return 'critical'
            
            # Check severity level
            if severity == 'critical' or severity == 'severe':
                # Check if it's a high urgency symptom
                if any(high in symptom_name for high in high_symptoms):
                    return 'critical'
                return 'high'
        
        # Check for missed medications
        for medication in entities.get('medications', []):
            if medication.get('action') in ['missed', 'forgot']:
                return 'medium'
        
        # Default to low if symptoms are mild
        if entities.get('symptoms'):
            return 'medium'
        
        return 'low'
    
    def get_tool_schema(self) -> Dict[str, Any]:
        """Get the tool schema for agent integration.
        
        Returns:
            Tool schema dictionary
        """
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "Natural language text to extract entities from"
                    }
                },
                "required": ["text"]
            }
        }


# Global instance
_entity_extractor: Optional[EntityExtractor] = None


def get_entity_extractor() -> EntityExtractor:
    """Get or create the global EntityExtractor instance.
    
    Returns:
        EntityExtractor instance
    """
    global _entity_extractor
    if _entity_extractor is None:
        _entity_extractor = EntityExtractor()
    return _entity_extractor
