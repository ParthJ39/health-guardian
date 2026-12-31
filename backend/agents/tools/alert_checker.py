"""
Alert checker tool for Guardian Agent.
Determines severity and alert levels for symptoms and events.
"""

from typing import Dict, Any, Optional, List
import logging

from backend.config import get_settings
from backend.core.danger import check_text, worst

logger = logging.getLogger(__name__)


class AlertChecker:
    """Tool for determining alert severity levels."""
    
    def __init__(self):
        """Initialize alert checker."""
        self.name = "check_alert_level"
        self.description = "Determine severity and alert level for symptoms or health events"
        
        # Critical symptoms requiring immediate attention
        self.critical_symptoms = [
            'chest pain', 'difficulty breathing', 'severe bleeding', 
            'unconscious', 'stroke symptoms', 'heart attack', 'seizure',
            'severe allergic reaction', 'can\'t breathe'
        ]
        
        # High priority symptoms
        self.high_symptoms = [
            'severe pain', 'high fever', 'confusion', 'severe dizziness',
            'fainting', 'severe headache', 'blurred vision', 'slurred speech',
            'numbness', 'weakness'
        ]
        
        # Moderate symptoms
        self.moderate_symptoms = [
            'persistent pain', 'moderate fever', 'nausea', 'vomiting',
            'diarrhea', 'rash', 'swelling', 'cough'
        ]
    
    def execute(
        self,
        symptom: Optional[str] = None,
        severity: Optional[str] = None,
        context: Optional[Dict[str, Any]] = None,
        medications: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Check alert level for a symptom or event.
        
        Args:
            symptom: Symptom name
            severity: Severity level (mild, moderate, severe, critical)
            context: Additional context (duration, related medications, etc.)
            medications: List of current medications
            
        Returns:
            Alert level result with recommendations
        """
        try:
            if not symptom:
                return {
                    "alert_level": "low",
                    "requires_attention": False,
                    "recommendation": "No specific symptoms reported"
                }
            
            symptom_lower = symptom.lower()
            context = context or {}
            medications = medications or []
            
            # The same danger rules that read the person's own words
            danger = worst(check_text(symptom))
            if danger and danger.level == "critical":
                return self._create_critical_alert(symptom, context)

            # Check for critical symptoms
            if any(critical in symptom_lower for critical in self.critical_symptoms):
                return self._create_critical_alert(symptom, context)
            
            # Check severity level
            if severity and severity.lower() in ['critical', 'severe']:
                return self._create_high_alert(symptom, severity, context)
            
            # Check for high priority symptoms
            if danger or any(high in symptom_lower for high in self.high_symptoms):
                return self._create_high_alert(symptom, severity, context)
            
            # Check for moderate symptoms
            if any(mod in symptom_lower for mod in self.moderate_symptoms):
                return self._create_moderate_alert(symptom, severity, context)
            
            # Check duration
            duration = context.get('duration', '')
            if 'days' in duration or 'weeks' in duration:
                return self._create_moderate_alert(symptom, severity, context)
            
            # Default to low
            return self._create_low_alert(symptom, severity, context)
            
        except Exception as e:
            logger.error(f"Alert checker error: {e}")
            return {
                "alert_level": "medium",
                "requires_attention": True,
                "recommendation": "Unable to determine severity. Please consult your doctor.",
                "error": str(e)
            }
    
    def _create_critical_alert(self, symptom: str, context: Dict) -> Dict[str, Any]:
        """Create critical alert response."""
        return {
            "alert_level": "critical",
            "requires_attention": True,
            "urgency": "immediate",
            "recommendation": f"Get medical help now. Call {get_settings().emergency_numbers} or go to the nearest hospital.",
            "symptom": symptom,
            "context": context,
            "action": "emergency"
        }
    
    def _create_high_alert(self, symptom: str, severity: Optional[str], context: Dict) -> Dict[str, Any]:
        """Create high priority alert response."""
        return {
            "alert_level": "high",
            "requires_attention": True,
            "urgency": "soon",
            "recommendation": "Contact your doctor today.",
            "symptom": symptom,
            "severity": severity,
            "context": context,
            "action": "contact_doctor"
        }
    
    def _create_moderate_alert(self, symptom: str, severity: Optional[str], context: Dict) -> Dict[str, Any]:
        """Create moderate alert response."""
        return {
            "alert_level": "medium",
            "requires_attention": True,
            "urgency": "monitor",
            "recommendation": "Monitor this symptom. If it persists or worsens, contact your doctor.",
            "symptom": symptom,
            "severity": severity,
            "context": context,
            "action": "monitor"
        }
    
    def _create_low_alert(self, symptom: str, severity: Optional[str], context: Dict) -> Dict[str, Any]:
        """Create low priority alert response."""
        return {
            "alert_level": "low",
            "requires_attention": False,
            "urgency": "none",
            "recommendation": "Symptom logged. Monitor and mention to your doctor at your next visit if it continues.",
            "symptom": symptom,
            "severity": severity or "mild",
            "context": context,
            "action": "log_only"
        }
    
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
                    "symptom": {
                        "type": "string",
                        "description": "Symptom name or description"
                    },
                    "severity": {
                        "type": "string",
                        "enum": ["mild", "moderate", "severe", "critical"],
                        "description": "Severity level"
                    },
                    "context": {
                        "type": "object",
                        "description": "Additional context like duration, related medications"
                    },
                    "medications": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "List of current medications"
                    }
                },
                "required": []
            }
        }


# Global instance
_alert_checker: Optional[AlertChecker] = None


def get_alert_checker() -> AlertChecker:
    """Get or create the global AlertChecker instance.
    
    Returns:
        AlertChecker instance
    """
    global _alert_checker
    if _alert_checker is None:
        _alert_checker = AlertChecker()
    return _alert_checker
