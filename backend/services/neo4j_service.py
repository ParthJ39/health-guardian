"""
Neo4j database service for Family Health Guardian.
Handles all graph database operations using Cypher queries.
"""

from neo4j import GraphDatabase, Driver
from typing import Dict, Any, List, Optional
import json
import logging
from datetime import datetime, timedelta, timezone
from backend.config import get_settings

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize settings
settings = get_settings()


def serialize_neo4j_types(obj):
    """Convert Neo4j types to JSON-serializable types.
    
    Args:
        obj: Object to serialize
        
    Returns:
        JSON-serializable object
    """
    from neo4j.time import DateTime
    
    if isinstance(obj, DateTime):
        return obj.iso_format()
    elif isinstance(obj, dict):
        return {k: serialize_neo4j_types(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [serialize_neo4j_types(item) for item in obj]
    return obj


class Neo4jService:
    """Service for interacting with Neo4j graph database."""
    
    def __init__(self):
        """Initialize Neo4j connection."""
        self.driver: Driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password)
        )
        logger.info(f"Neo4j service initialized: {settings.neo4j_uri}")
        self._verify_connection()
    
    def _verify_connection(self):
        """Verify database connection is working."""
        try:
            with self.driver.session() as session:
                result = session.run("RETURN 1 AS num")
                result.single()
                logger.info("Neo4j connection verified successfully")
        except Exception as e:
            logger.error(f"Neo4j connection failed: {e}")
            raise
    
    def close(self):
        """Close the database connection."""
        if self.driver:
            self.driver.close()
            logger.info("Neo4j connection closed")
    
    # ==================== PATIENT OPERATIONS ====================
    
    def get_all_patients(self) -> List[Dict[str, Any]]:
        """Retrieve all patients from graph.
        
        Returns:
            List of patient dictionaries
        """
        query = """
        MATCH (p:Patient)
        RETURN p
        ORDER BY p.name
        """
        
        with self.driver.session() as session:
            result = session.run(query)
            patients = []
            for record in result:
                patients.append(serialize_neo4j_types(dict(record['p'])))
            return patients
    
    def get_patient(self, patient_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve patient information from graph.
        
        Args:
            patient_id: Patient identifier
            
        Returns:
            Patient data dictionary or None if not found
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        OPTIONAL MATCH (p)-[:HAS_CONDITION]->(c:Condition)
        RETURN p, collect(c) as conditions
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id)
            record = result.single()
            
            if not record:
                return None
            
            patient = dict(record['p'])
            patient['conditions'] = [dict(c) for c in record['conditions'] if c]
            
            # Serialize Neo4j types
            patient = serialize_neo4j_types(patient)
            
            return patient
    
    def create_patient(self, patient_data: Dict[str, Any]) -> Dict[str, Any]:
        """Create a new patient node in graph.
        
        Args:
            patient_data: Patient information
            
        Returns:
            Created patient data
        """
        query = """
        CREATE (p:Patient {
            id: $id,
            name: $name,
            age: $age,
            gender: $gender,
            created_at: datetime(),
            emergency_contact: coalesce($emergency_contact, ""),
            care_circle: $care_circle
        })
        RETURN p
        """
        
        with self.driver.session() as session:
            result = session.run(query, **patient_data)
            return serialize_neo4j_types(dict(result.single()['p']))
    
    # ==================== MEDICATION OPERATIONS ====================
    
    def get_medications(self, patient_id: str) -> List[Dict[str, Any]]:
        """Get all medications for a patient.
        
        Args:
            patient_id: Patient identifier
            
        Returns:
            List of medications
        """
        query = """
        MATCH (p:Patient {id: $patient_id})-[r:TAKES]->(m:Medication)
        RETURN m, r
        ORDER BY r.start_date DESC
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id)
            medications = []
            
            for record in result:
                med = dict(record['m'])
                rel = dict(record['r'])
                med.update(rel)
                medications.append(med)
            
            # Serialize Neo4j types
            medications = serialize_neo4j_types(medications)
            
            return medications
    
    def add_medication(self, patient_id: str, medication_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add medication to patient's regimen.
        
        Args:
            patient_id: Patient identifier
            medication_data: Medication information
            
        Returns:
            Created medication data
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (m:Medication {
            name: $name,
            generic_name: $generic_name,
            dosage: $dosage,
            frequency: $frequency,
            route: $route,
            purpose: $purpose
        })
        CREATE (p)-[r:TAKES {
            start_date: datetime($start_date),
            time_schedule: $time_schedule,
            prescribing_doctor: $prescribing_doctor
        }]->(m)
        RETURN m, r
        """
        
        with self.driver.session() as session:
            result = session.run(
                query,
                patient_id=patient_id,
                **medication_data
            )
            record = result.single()
            med = dict(record['m'])
            rel = dict(record['r'])
            med.update(rel)
            return med
    
    def get_side_effects(self, medication_name: str) -> List[str]:
        """Query known side effects for a medication.
        
        Args:
            medication_name: Medication name
            
        Returns:
            List of side effect names
        """
        query = """
        MATCH (m:Medication {name: $med_name})-[:CAUSES]->(s:SideEffect)
        RETURN s.name as side_effect
        """
        
        with self.driver.session() as session:
            result = session.run(query, med_name=medication_name)
            return [record['side_effect'] for record in result]
    
    def check_interactions(self, med1: str, med2: str) -> Optional[Dict[str, Any]]:
        """Check for drug interactions between two medications.
        
        Args:
            med1: First medication name
            med2: Second medication name
            
        Returns:
            Interaction data or None
        """
        query = """
        MATCH (m1:Medication {name: $med1})-[i:INTERACTS_WITH]->(m2:Medication {name: $med2})
        RETURN i.severity as severity, i.description as description
        """
        
        with self.driver.session() as session:
            result = session.run(query, med1=med1, med2=med2)
            record = result.single()
            
            if record:
                return {
                    'severity': record['severity'],
                    'description': record['description'],
                    'medications': [med1, med2]
                }
            return None
    
    # ==================== SYMPTOM OPERATIONS ====================
    
    def log_symptom(self, patient_id: str, symptom_data: Dict[str, Any]) -> Dict[str, Any]:
        """Log a symptom to the graph.
        
        Args:
            patient_id: Patient identifier
            symptom_data: Symptom information
            
        Returns:
            Created symptom data
        """
        # Ensure required fields have defaults
        symptom_data.setdefault('duration', 'unknown')
        symptom_data.setdefault('description', '')
        symptom_data.setdefault('context', '')
        symptom_data.setdefault('severity', 'moderate')
        symptom_data.setdefault('logged_by', '')
        
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (s:Symptom {
            name: $name,
            severity: $severity,
            timestamp: datetime($timestamp),
            duration: $duration,
            description: $description,
            context: $context,
            logged_by: $logged_by
        })
        CREATE (p)-[r:EXPERIENCED {
            date: datetime($timestamp),
            severity: $severity
        }]->(s)
        """
        
        # Add relationship to medication if specified
        if symptom_data.get('related_medication'):
            query += """
            WITH s, p
            MATCH (m:Medication {name: $related_medication})<-[:TAKES]-(p)
            CREATE (s)-[:POSSIBLY_CAUSED_BY]->(m)
            """
        
        query += " RETURN s"
        
        with self.driver.session() as session:
            result = session.run(
                query,
                patient_id=patient_id,
                timestamp=symptom_data.pop('timestamp', None) or datetime.now().isoformat(),
                **symptom_data
            )
            symptom_result = dict(result.single()['s'])
            
            # Serialize Neo4j types
            symptom_result = serialize_neo4j_types(symptom_result)
            
            return symptom_result
    
    def get_symptoms(
        self, 
        patient_id: str, 
        start_date: Optional[str] = None,
        end_date: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """Get patient symptoms within date range.
        
        Args:
            patient_id: Patient identifier
            start_date: Start date (ISO format)
            end_date: End date (ISO format)
            
        Returns:
            List of symptoms
        """
        query = """
        MATCH (p:Patient {id: $patient_id})-[:EXPERIENCED]->(s:Symptom)
        """
        
        if start_date:
            query += " WHERE s.timestamp >= datetime($start_date)"
        if end_date:
            query += " AND s.timestamp <= datetime($end_date)" if start_date else " WHERE s.timestamp <= datetime($end_date)"
        
        query += " RETURN s ORDER BY s.timestamp DESC"
        
        with self.driver.session() as session:
            result = session.run(
                query,
                patient_id=patient_id,
                start_date=start_date,
                end_date=end_date
            )
            symptoms = [dict(record['s']) for record in result]
            
            # Serialize Neo4j types
            symptoms = serialize_neo4j_types(symptoms)
            
            return symptoms
    
    # ==================== EVENT OPERATIONS ====================
    
    def log_event(self, patient_id: str, event_data: Dict[str, Any]) -> Dict[str, Any]:
        """Log a general health event.
        
        Args:
            patient_id: Patient identifier
            event_data: Event information
            
        Returns:
            Created event data
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (e:Event {
            type: $event_type,
            description: $description,
            timestamp: datetime($timestamp),
            alert_level: $alert_level,
            metadata: $metadata,
            logged_by: $logged_by
        })
        CREATE (p)-[:HAS_EVENT]->(e)
        RETURN e
        """
        
        with self.driver.session() as session:
            result = session.run(
                query,
                patient_id=patient_id,
                event_type=event_data.get('type') or event_data.get('event_type'),
                logged_by=event_data.get('logged_by') or '',
                description=event_data.get('description'),
                timestamp=event_data.get('timestamp') or datetime.now().isoformat(),
                alert_level=event_data.get('alert_level', 'low'),
                metadata=event_data['metadata'] if isinstance(event_data.get('metadata'), str) else json.dumps(event_data.get('metadata') or {})
            )
            event_result = dict(result.single()['e'])
            
            # Serialize Neo4j types
            event_result = serialize_neo4j_types(event_result)
            
            return event_result
    
    def get_patient_timeline(
        self, 
        patient_id: str, 
        days: int = 30
    ) -> List[Dict[str, Any]]:
        """Get comprehensive patient timeline (symptoms, events, medications).
        
        Args:
            patient_id: Patient identifier
            days: Number of days to look back
            
        Returns:
            Timeline of all patient activities
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        OPTIONAL MATCH (p)-[:EXPERIENCED]->(s:Symptom)
        OPTIONAL MATCH (p)-[:HAS_EVENT]->(e:Event)
        RETURN 
            collect(DISTINCT {type: 'symptom', data: s, timestamp: s.timestamp}) +
            collect(DISTINCT {type: 'event', data: e, timestamp: e.timestamp}) as timeline
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id)
            record = result.single()
            
            if record:
                timeline = []
                cutoff_date = datetime.now(timezone.utc) - timedelta(days=days)
                
                for item in record['timeline']:
                    if item['data']:
                        # Parse timestamp
                        ts_str = item.get('timestamp')
                        try:
                            if ts_str:
                                # Handle Neo4j DateTime object or string with nanoseconds
                                ts_string = str(ts_str).replace('Z', '+00:00')
                                # Fix nanoseconds (python only supports 6 digits for microseconds)
                                if '.' in ts_string:
                                    main_part, frac_part = ts_string.split('.')
                                    # Split fraction from timezone if present
                                    if '+' in frac_part:
                                        frac, tz = frac_part.split('+')
                                        tz = '+' + tz
                                    elif '-' in frac_part and len(frac_part.split('-')) > 1:
                                        # This is tricky with negative timezone, assume +00:00 for now if complex
                                        parts = frac_part.split('-')
                                        frac = parts[0]
                                        tz = '-' + '-'.join(parts[1:])
                                    else:
                                        frac = frac_part
                                        tz = ''
                                        
                                    # Truncate to 6 digits
                                    frac = frac[:6]
                                    ts_string = f"{main_part}.{frac}{tz}"
                                    
                                item_date = datetime.fromisoformat(ts_string)
                                
                                # Filter
                                if item_date >= cutoff_date:
                                    # Serialize each item completely
                                    serialized_item = {
                                        'type': item['type'],
                                        'timestamp': str(ts_str),
                                        'data': dict(item['data']) if item['data'] else {}
                                    }
                                    timeline.append(serialized_item)
                        except Exception as e:
                            # Log parsing error but verify other items
                            print(f"Error parsing timestamp {ts_str}: {e}")
                            continue
                
                # Sort by timestamp (use .get() to handle missing timestamps)
                timeline.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
                
                # Serialize ALL Neo4j types recursively
                timeline = serialize_neo4j_types(timeline)
                
                return timeline
            return []
    
    # ==================== CRUD OPERATIONS ====================
    
    def add_medication(self, patient_id: str, med_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add a medication to a patient's regimen.

        The Medication node is shared reference data (merged by name); the
        patient's own dose, schedule and doctor live on the TAKES relationship.
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        MERGE (m:Medication {name: $name})
        ON CREATE SET m.generic_name = $generic_name, m.route = $route,
                      m.purpose = $purpose, m.dosage = $dosage, m.frequency = $frequency
        MERGE (p)-[r:TAKES]->(m)
        SET r.start_date = datetime($start_date), r.active = true,
            r.dosage = $dosage, r.frequency = $frequency, r.purpose = $purpose,
            r.time_schedule = $time_schedule, r.prescribing_doctor = $prescribing_doctor
        RETURN m, r
        """
        params = {
            "generic_name": med_data.get("generic_name") or med_data["name"],
            "route": med_data.get("route") or "oral",
            "time_schedule": med_data.get("time_schedule") or [],
            "prescribing_doctor": med_data.get("prescribing_doctor") or "",
            **{k: med_data.get(k) for k in ("name", "dosage", "frequency", "purpose", "start_date")},
        }
        with self.driver.session() as session:
            record = session.run(query, patient_id=patient_id, **params).single()
            if record:
                med = dict(record['m'])
                med.update(dict(record['r']))
                return serialize_neo4j_types(med)
            return None
    
    def update_medication(self, patient_id: str, med_name: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing medication."""
        set_clauses = [f"m.{key} = ${key}" for key in updates.keys() if key != 'active']
        
        query = f"""
        MATCH (p:Patient {{id: $patient_id}})-[r:TAKES]->(m:Medication {{name: $med_name}})
        SET {', '.join(set_clauses) if set_clauses else ''}
        """ + (", r.active = $active" if 'active' in updates else "") + """
        RETURN m, r
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, med_name=med_name, **updates)
            record = result.single()
            
            if record:
                med = dict(record['m'])
                rel = dict(record['r'])
                med.update(rel)
                return serialize_neo4j_types(med)
            return None
    
    def delete_medication(self, patient_id: str, med_name: str) -> bool:
        """Delete a medication."""
        query = """
        MATCH (p:Patient {id: $patient_id})-[r:TAKES]->(m:Medication {name: $med_name})
        DELETE r
        WITH m
        WHERE NOT (m)--()
        DELETE m
        RETURN count(m) as deleted
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, med_name=med_name)
            record = result.single()
            return record is not None
    
    def add_condition(self, patient_id: str, cond_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add a new medical condition."""
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (c:Condition {
            name: $name,
            diagnosed_date: datetime($diagnosed_date),
            severity: $severity,
            status: $status
        })
        CREATE (p)-[r:HAS_CONDITION {since: datetime($diagnosed_date)}]->(c)
        RETURN c
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, **cond_data)
            record = result.single()
            
            if record:
                return serialize_neo4j_types(dict(record['c']))
            return None
    
    def delete_condition(self, patient_id: str, cond_name: str) -> bool:
        """Delete a medical condition."""
        query = """
        MATCH (p:Patient {id: $patient_id})-[r:HAS_CONDITION]->(c:Condition {name: $cond_name})
        DELETE r, c
        RETURN count(c) as deleted
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, cond_name=cond_name)
            record = result.single()
            return record is not None


# Global service instance
_neo4j_service: Optional[Neo4jService] = None


def get_neo4j_service() -> Neo4jService:
    """Get or create the global Neo4j service instance.
    
    Returns:
        Neo4jService instance
    """
    global _neo4j_service
    if _neo4j_service is None:
        _neo4j_service = Neo4jService()
    return _neo4j_service
