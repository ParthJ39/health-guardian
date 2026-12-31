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
from backend.core.clock import zone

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
        return obj.iso_format().split('[')[0]  # keep the offset, drop the zone name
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
        OPTIONAL MATCH (p)-[r:HAS_CONDITION]->(c:Condition)
        RETURN p, collect(CASE WHEN c IS NULL THEN NULL ELSE {c: properties(c), r: properties(r)} END) as conditions
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id)
            record = result.single()
            
            if not record:
                return None
            
            patient = dict(record['p'])
            patient['conditions'] = [{**c['c'], **c['r']} for c in record['conditions'] if c]
            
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
            care_circle: $care_circle,
            timezone: $timezone
        })
        RETURN p
        """
        patient_data = {**patient_data, "timezone": patient_data.get("timezone") or settings.default_timezone}
        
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
                timestamp=symptom_data.pop('timestamp', None) or datetime.now(zone(settings.default_timezone)).isoformat(),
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
        # A bare date means the whole day, so a report ending today includes today.
        def edge(day, extra):
            if day and len(day) == 10:
                start = datetime.fromisoformat(day).replace(tzinfo=zone(settings.default_timezone))
                return (start + timedelta(days=extra)).isoformat()
            return day
        start_date, end_date = edge(start_date, 0), edge(end_date, 1)

        query = """
        MATCH (p:Patient {id: $patient_id})-[:EXPERIENCED]->(s:Symptom)
        """
        
        if start_date:
            query += " WHERE s.timestamp >= datetime($start_date)"
        if end_date:
            query += " AND s.timestamp < datetime($end_date)" if start_date else " WHERE s.timestamp < datetime($end_date)"
        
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
                timestamp=event_data.get('timestamp') or datetime.now(zone(settings.default_timezone)).isoformat(),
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
        MATCH (:Patient {id: $patient_id})-[:EXPERIENCED|HAS_EVENT]->(n)
        WHERE n.timestamp >= datetime($since)
        RETURN toLower(labels(n)[0]) AS type, n.timestamp AS timestamp, properties(n) AS data
        ORDER BY n.timestamp DESC
        """
        since = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()
        with self.driver.session() as session:
            return [serialize_neo4j_types(r.data()) for r in session.run(query, patient_id=patient_id, since=since)]

    # ==================== CRUD OPERATIONS ====================
    
    # What belongs to this patient's use of a medicine. It lives on TAKES, never on the shared medicine.
    TAKES_FIELDS = ("dosage", "frequency", "purpose", "time_schedule", "prescribing_doctor", "active", "brand", "ingredient",
                    "strength", "list_code", "repeat", "weekdays", "end_date", "food", "confirm", "confirm_note", "pending",
                    "effective_from", "added_by", "changed_at")

    def add_medication(self, patient_id: str, med_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Add a medication to a patient's regimen.

        The Medication node is shared reference data (merged by name); the
        patient's own dose, schedule and doctor live on the TAKES relationship.
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        MERGE (m:Medication {name: $name})
        ON CREATE SET m.generic_name = $generic_name, m.route = $route
        MERGE (p)-[r:TAKES]->(m)
        SET r = $takes, r.start_date = datetime($start_date)
        RETURN m, r
        """
        now = datetime.now(timezone.utc)
        takes = {k: med_data[k] for k in self.TAKES_FIELDS if med_data.get(k) is not None}
        takes = {"active": True, "time_schedule": [], "effective_from": now.replace(microsecond=0).isoformat(), **takes}
        with self.driver.session() as session:
            record = session.run(
                query, patient_id=patient_id, name=med_data["name"], takes=takes,
                generic_name=med_data.get("generic_name") or med_data.get("ingredient") or med_data["name"],
                route=med_data.get("route") or "oral", start_date=med_data.get("start_date") or now.isoformat(),
            ).single()
            return serialize_neo4j_types({**dict(record["m"]), **dict(record["r"])}) if record else None

    def update_medication(self, patient_id: str, med_name: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Change how this patient takes a medicine. Other patients on the same medicine are not affected."""
        changes = {k: v for k, v in updates.items() if k in self.TAKES_FIELDS}
        with self.driver.session() as session:
            record = session.run("""
                MATCH (:Patient {id: $patient_id})-[r:TAKES]->(m:Medication {name: $name})
                SET r += $changes RETURN m, r
            """, patient_id=patient_id, name=med_name, changes=changes).single()
            return serialize_neo4j_types({**dict(record["m"]), **dict(record["r"])}) if record else None

    def delete_medication(self, patient_id: str, med_name: str) -> bool:
        """Stop tracking a medicine for this patient. The shared medicine and past doses stay."""
        with self.driver.session() as session:
            return session.run("""
                MATCH (:Patient {id: $patient_id})-[r:TAKES]->(:Medication {name: $name})
                DELETE r RETURN count(*) AS n
            """, patient_id=patient_id, name=med_name).single()["n"] > 0

    def add_condition(self, patient_id: str, cond_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Link a condition to a patient. The Condition node is shared; date and severity are the patient's own."""
        with self.driver.session() as session:
            record = session.run("""
                MATCH (p:Patient {id: $patient_id})
                MERGE (c:Condition {name: $name})
                MERGE (p)-[r:HAS_CONDITION]->(c)
                SET r.diagnosed_date = datetime($diagnosed_date), r.severity = $severity, r.status = $status
                RETURN c, r
            """, patient_id=patient_id, **cond_data).single()
            return serialize_neo4j_types({**dict(record["c"]), **dict(record["r"])}) if record else None

    def delete_condition(self, patient_id: str, cond_name: str) -> bool:
        """Remove a condition from this patient only."""
        with self.driver.session() as session:
            return session.run("""
                MATCH (:Patient {id: $patient_id})-[r:HAS_CONDITION]->(:Condition {name: $name})
                DELETE r RETURN count(*) AS n
            """, patient_id=patient_id, name=cond_name).single()["n"] > 0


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
