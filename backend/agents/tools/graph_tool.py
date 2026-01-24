"""
Graph query tool for Guardian Agent.
Provides interface for querying the Neo4j knowledge graph.
"""

from typing import Dict, Any, List, Optional
import logging
from backend.services.neo4j_service import get_neo4j_service

logger = logging.getLogger(__name__)


class GraphTool:
    """Tool for querying the Neo4j knowledge graph."""
    
    def __init__(self):
        """Initialize graph tool with Neo4j service."""
        self.neo4j = get_neo4j_service()
        self.name = "graph_query"
        self.description = "Query patient health data from the knowledge graph including medications, side effects, and interactions"
    
    def execute(
        self,
        query_type: str,
        patient_id: Optional[str] = None,
        medication_name: Optional[str] = None,
        med1: Optional[str] = None,
        med2: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Execute a graph query based on query type.
        
        Args:
            query_type: Type of query to execute
            patient_id: Patient identifier (if needed)
            medication_name: Medication name (if needed)
            med1, med2: Medication names for interaction check
            **kwargs: Additional query parameters
            
        Returns:
            Query results dictionary
        """
        try:
            if query_type == "get_patient":
                return self._get_patient(patient_id)
            
            elif query_type == "get_medications":
                return self._get_medications(patient_id)
            
            elif query_type == "get_side_effects":
                return self._get_side_effects(medication_name)
            
            elif query_type == "check_interactions":
                return self._check_interactions(med1, med2)
            
            elif query_type == "get_patient_timeline":
                days = kwargs.get('days', 30)
                return self._get_patient_timeline(patient_id, days)
            
            elif query_type == "get_symptoms":
                return self._get_symptoms(patient_id, kwargs.get('start_date'), kwargs.get('end_date'))
            
            else:
                logger.error(f"Unknown query type: {query_type}")
                return {"error": f"Unknown query type: {query_type}"}
        
        except Exception as e:
            logger.error(f"Graph query error: {e}")
            return {"error": str(e)}
    
    def _get_patient(self, patient_id: str) -> Dict[str, Any]:
        """Get patient information."""
        patient = self.neo4j.get_patient(patient_id)
        if patient:
            return {
                "success": True,
                "patient": patient
            }
        return {
            "success": False,
            "error": "Patient not found"
        }
    
    def _get_medications(self, patient_id: str) -> Dict[str, Any]:
        """Get patient's current medications."""
        medications = self.neo4j.get_medications(patient_id)
        return {
            "success": True,
            "medications": medications,
            "count": len(medications)
        }
    
    def _get_side_effects(self, medication_name: str) -> Dict[str, Any]:
        """Get known side effects for a medication."""
        side_effects = self.neo4j.get_side_effects(medication_name)
        return {
            "success": True,
            "medication": medication_name,
            "side_effects": side_effects,
            "count": len(side_effects)
        }
    
    def _check_interactions(self, med1: str, med2: str) -> Dict[str, Any]:
        """Check for drug interactions."""
        interaction = self.neo4j.check_interactions(med1, med2)
        if interaction:
            return {
                "success": True,
                "interaction_found": True,
                "interaction": interaction
            }
        return {
            "success": True,
            "interaction_found": False,
            "message": "No known interaction"
        }
    
    def _get_patient_timeline(self, patient_id: str, days: int) -> Dict[str, Any]:
        """Get patient timeline of events and symptoms."""
        timeline = self.neo4j.get_patient_timeline(patient_id, days)
        return {
            "success": True,
            "timeline": timeline,
            "count": len(timeline),
            "days": days
        }
    
    def _get_symptoms(self, patient_id: str, start_date: Optional[str], end_date: Optional[str]) -> Dict[str, Any]:
        """Get patient symptoms within date range."""
        symptoms = self.neo4j.get_symptoms(patient_id, start_date, end_date)
        return {
            "success": True,
            "symptoms": symptoms,
            "count": len(symptoms)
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
                    "query_type": {
                        "type": "string",
                        "enum": [
                            "get_patient",
                            "get_medications",
                            "get_side_effects",
                            "check_interactions",
                            "get_patient_timeline",
                            "get_symptoms"
                        ],
                        "description": "Type of query to execute"
                    },
                    "patient_id": {
                        "type": "string",
                        "description": "Patient identifier"
                    },
                    "medication_name": {
                        "type": "string",
                        "description": "Medication name for side effect lookup"
                    },
                    "med1": {
                        "type": "string",
                        "description": "First medication for interaction check"
                    },
                    "med2": {
                        "type": "string",
                        "description": "Second medication for interaction check"
                    },
                    "days": {
                        "type": "integer",
                        "description": "Number of days for timeline query"
                    },
                    "start_date": {
                        "type": "string",
                        "description": "Start date for symptom query (ISO format)"
                    },
                    "end_date": {
                        "type": "string",
                        "description": "End date for symptom query (ISO format)"
                    }
                },
                "required": ["query_type"]
            }
        }


# Global instance
_graph_tool: Optional[GraphTool] = None


def get_graph_tool() -> GraphTool:
    """Get or create the global GraphTool instance.
    
    Returns:
        GraphTool instance
    """
    global _graph_tool
    if _graph_tool is None:
        _graph_tool = GraphTool()
    return _graph_tool
