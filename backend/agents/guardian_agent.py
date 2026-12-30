"""
Guardian Agent orchestrator for Family Health Guardian.
Coordinates tool usage and manages the agent workflow.
"""

from typing import Dict, Any, Optional
import json
import logging
from backend.agents.tools.graph_tool import get_graph_tool
from backend.agents.tools.entity_extractor import get_entity_extractor
from backend.agents.tools.alert_checker import get_alert_checker
from backend.agents.prompts.system_prompts import GUARDIAN_SYSTEM_INSTRUCTION
from backend.services.llm_service import get_llm_service
from backend.services.neo4j_service import get_neo4j_service

logger = logging.getLogger(__name__)

ALERT_RANK = {'low': 0, 'medium': 1, 'high': 2, 'critical': 3}


def highest_alert_level(alerts: list) -> str:
    """Most severe alert level, by clinical rank (not alphabetical)."""
    levels = [a.get('alert_level', 'low') for a in alerts] + ['low']
    return max(levels, key=lambda level: ALERT_RANK.get(level, 0))


def medication_event_type(action: Optional[str]) -> str:
    """Map an extracted medication action to the event type adherence reads."""
    if action in ('took', 'taking'):
        return 'medication_taken'
    if action in ('missed', 'forgot'):
        return 'medication_missed'
    return 'medication_mentioned'


class GuardianAgent:
    """
    Guardian Agent orchestrator.
    Manages the workflow of processing user messages with tools and AI.
    """
    
    def __init__(self):
        """Initialize Guardian Agent with tools and services."""
        self.graph_tool = get_graph_tool()
        self.entity_extractor = get_entity_extractor()
        self.alert_checker = get_alert_checker()
        self.llm = get_llm_service()
        self.neo4j = get_neo4j_service()
        
        logger.info("Guardian Agent initialized with all tools")
    
    async def process_message(
        self,
        user_message: str,
        patient_id: str = "PAT001",
        chat_history: list = [],
        logged_by: str = ""
    ) -> Dict[str, Any]:
        """Process a user message through the complete agent workflow.
        
        Args:
            user_message: User's input message
            patient_id: Patient identifier
            
        Returns:
            Response dictionary with AI response and metadata
        """
        logger.info(f"Processing message for patient {patient_id}: {user_message[:50]}...")
        
        try:
            # Step 1: Extract entities
            logger.info("Step 1: Extracting entities...")
            entities = await self.entity_extractor.execute(user_message)
            
            # Step 2: Query graph for context
            logger.info("Step 2: Querying knowledge graph...")
            context = {}
            
            # Get patient medications and conditions
            med_result = self.graph_tool.execute(
                query_type="get_medications",
                patient_id=patient_id
            )
            context['current_medications'] = med_result.get('medications', [])
            
            patient_profile = self.neo4j.get_patient(patient_id)
            context['conditions'] = patient_profile.get('conditions', []) if patient_profile else []
            
            # Check for side effects if symptoms present
            side_effects_found = []
            for symptom in entities.get('symptoms', []):
                symptom_name = symptom.get('name', '').lower()
                
                for med in context['current_medications']:
                    med_name = med.get('name')
                    if med_name:
                        se_result = self.graph_tool.execute(
                            query_type="get_side_effects",
                            medication_name=med_name
                        )
                        side_effects = se_result.get('side_effects', [])
                        
                        # Check if symptom matches known side effect
                        if any(symptom_name in se.lower() for se in side_effects):
                            side_effects_found.append({
                                'medication': med_name,
                                'symptom': symptom_name,
                                'known_side_effect': True
                            })
            
            context['potential_side_effects'] = side_effects_found
            
            # Step 3: Check alert levels for symptoms
            logger.info("Step 3: Checking alert levels...")
            alerts = []
            for symptom in entities.get('symptoms', []):
                alert_result = self.alert_checker.execute(
                    symptom=symptom.get('name'),
                    severity=symptom.get('severity'),
                    context={'original_text': user_message},
                    medications=[m.get('name') for m in context['current_medications']]
                )
                alerts.append(alert_result)
            
            context['alerts'] = alerts
            
            # Step 4: Log to graph
            logger.info("Step 4: Logging to graph...")
            logged_items = []
            
            # Log symptoms
            for symptom in entities.get('symptoms', []):
                try:
                    symptom_data = {
                        'name': symptom.get('name'),
                        'severity': symptom.get('severity', 'moderate'),
                        'description': user_message,
                        'context': symptom.get('context', ''),
                        'logged_by': logged_by
                    }
                    self.neo4j.log_symptom(patient_id, symptom_data)
                    logged_items.append(f"symptom: {symptom.get('name')}")
                except Exception as e:
                    logger.error(f"Error logging symptom: {e}")
            
            # Log medication events
            for medication in entities.get('medications', []):
                try:
                    event_data = {
                        'type': medication_event_type(medication.get('action')),
                        'logged_by': logged_by,
                        'description': f"{medication.get('action', 'Mentioned')} {medication.get('name')}",
                        'alert_level': 'medium' if medication.get('action') in ['missed', 'forgot'] else 'low',
                        'metadata': json.dumps(medication)
                    }
                    self.neo4j.log_event(patient_id, event_data)
                    logged_items.append(f"medication event: {medication.get('name')}")
                except Exception as e:
                    logger.error(f"Error logging medication event: {e}")
            
            # Step 5: Generate AI response
            logger.info("Step 5: Generating AI response...")
            response_text = await self.llm.generate_response(
                user_message=user_message,
                context=context,
                system_instruction=GUARDIAN_SYSTEM_INSTRUCTION,
                chat_history=chat_history
            )
            
            # Compile final response
            result = {
                'status': 'success',
                'message': response_text,
                'entities': entities,
                'logged': logged_items,
                'context': {
                    'medication_count': len(context['current_medications']),
                    'potential_side_effects': side_effects_found,
                    'alerts': alerts,
                    'highest_alert': highest_alert_level(alerts)
                }
            }
            
            logger.info("Message processed successfully")
            return result
            
        except Exception as e:
            logger.error(f"Error processing message: {e}")
            import traceback
            traceback.print_exc()
            
            return {
                'status': 'error',
                'message': "I encountered an error processing your message. Please try again.",
                'error': str(e)
            }

    async def process_message_stream(
        self,
        user_message: str,
        patient_id: str = "PAT001",
        chat_history: list = [],
        logged_by: str = ""
    ):
        """Process a user message and stream the response back chunk by chunk.
        
        Yields dictionaries with type ('metadata' or 'content' or 'error') and data.
        """
        logger.info(f"Stream-Processing message for patient {patient_id}: {user_message[:50]}...")
        
        try:
            # Step 1: Extract entities
            logger.info("Step 1: Extracting entities...")
            entities = await self.entity_extractor.execute(user_message)
            
            # Step 2: Query graph for context
            logger.info("Step 2: Querying knowledge graph...")
            context = {}
            # Get patient medications and conditions
            med_result = self.graph_tool.execute(query_type="get_medications", patient_id=patient_id)
            context['current_medications'] = med_result.get('medications', [])
            
            patient_profile = self.neo4j.get_patient(patient_id)
            context['conditions'] = patient_profile.get('conditions', []) if patient_profile else []
            
            side_effects_found = []
            for symptom in entities.get('symptoms', []):
                symptom_name = symptom.get('name', '').lower()
                for med in context['current_medications']:
                    med_name = med.get('name')
                    if med_name:
                        se_result = self.graph_tool.execute(query_type="get_side_effects", medication_name=med_name)
                        side_effects = se_result.get('side_effects', [])
                        if any(symptom_name in se.lower() for se in side_effects):
                            side_effects_found.append({
                                'medication': med_name, 'symptom': symptom_name, 'known_side_effect': True
                            })
            context['potential_side_effects'] = side_effects_found
            
            # Step 3: Check alert levels for symptoms
            logger.info("Step 3: Checking alert levels...")
            alerts = []
            for symptom in entities.get('symptoms', []):
                alert_result = self.alert_checker.execute(
                    symptom=symptom.get('name'), severity=symptom.get('severity'),
                    context={'original_text': user_message},
                    medications=[m.get('name') for m in context['current_medications']]
                )
                alerts.append(alert_result)
            context['alerts'] = alerts
            
            # Step 4: Log to graph
            logger.info("Step 4: Logging to graph...")
            logged_items = []
            for symptom in entities.get('symptoms', []):
                try:
                    symptom_data = {
                        'name': symptom.get('name'), 'severity': symptom.get('severity', 'moderate'),
                        'description': user_message, 'context': symptom.get('context', ''),
                        'logged_by': logged_by
                    }
                    self.neo4j.log_symptom(patient_id, symptom_data)
                    logged_items.append(f"symptom: {symptom.get('name')}")
                except Exception as e:
                    logger.error(f"Error logging symptom: {e}")
            for medication in entities.get('medications', []):
                try:
                    event_data = {
                        'type': medication_event_type(medication.get('action')),
                        'logged_by': logged_by,
                        'description': f"{medication.get('action', 'Mentioned')} {medication.get('name')}",
                        'alert_level': 'medium' if medication.get('action') in ['missed', 'forgot'] else 'low',
                        'metadata': json.dumps(medication)
                    }
                    self.neo4j.log_event(patient_id, event_data)
                    logged_items.append(f"medication event: {medication.get('name')}")
                except Exception as e:
                    logger.error(f"Error logging medication event: {e}")
            
            # Yield the metadata immediately
            metadata = {
                'status': 'success',
                'entities': entities,
                'logged': logged_items,
                'context': {
                    'medication_count': len(context['current_medications']),
                    'potential_side_effects': side_effects_found,
                    'alerts': alerts,
                    'highest_alert': highest_alert_level(alerts)
                }
            }
            yield {"type": "metadata", "data": metadata}
            
            # Step 5: Stream AI response
            logger.info("Step 5: Streaming AI response...")
            async for chunk in self.llm.generate_response_stream(
                user_message=user_message,
                context=context,
                system_instruction=GUARDIAN_SYSTEM_INSTRUCTION,
                chat_history=chat_history
            ):
                yield {"type": "content", "data": chunk}
                
        except Exception as e:
            logger.error(f"Error process streaming message: {e}")
            import traceback
            traceback.print_exc()
            yield {
                "type": "error", 
                "data": {"status": "error", "message": "I encountered an error processing your message. Please try again."}
            }


# Global instance
_guardian_agent: Optional[GuardianAgent] = None


def get_guardian_agent() -> GuardianAgent:
    """Get or create the global Guardian Agent instance.
    
    Returns:
        GuardianAgent instance
    """
    global _guardian_agent
    if _guardian_agent is None:
        _guardian_agent = GuardianAgent()
    return _guardian_agent
