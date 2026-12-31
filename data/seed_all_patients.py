"""
Seed demo patient data into Neo4j database.
Loads all demo patients (demo_patient.json, demo_patient_2.json)
and creates all necessary nodes and relationships in the graph.
"""

import sys
import json
from pathlib import Path
from datetime import datetime
from neo4j import GraphDatabase
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings
from backend.core.clock import to_utc_text, zone
from data.recent_activity import load_recent_activity

# Load environment
load_dotenv()
settings = get_settings()

def load_patient(session, patient_data):
    """Load a single patient's data into the database."""
    print(f"\nEvaluating patient: {patient_data['name']} (ID: {patient_data['id']})")
    
    tz = patient_data.get('timezone') or settings.default_timezone
    # Doses are tracked from the start of today; the 30 days before that are generated below.
    midnight = datetime.now(zone(tz)).replace(hour=0, minute=0, second=0, microsecond=0)
    effective_from = to_utc_text(midnight)

    # Clean slate: remove this patient's own logs, then the patient
    session.run("""
        MATCH (:Patient {id: $id})-[:EXPERIENCED|HAS_EVENT|HAS_DOSE|HAS_MESSAGE|REACHED_BY|HAS_PROMPT|HAS_NOTICE|HAS_PRESCRIPTION|HAS_QUESTION]->(n)
        DETACH DELETE n
    """, id=patient_data['id']).consume()
    session.run("""
        MATCH (p:Patient {id: $id})
        OPTIONAL MATCH (p)-[r]-()
        DELETE r, p
    """, id=patient_data['id'])
    
    # 1. Create patient node
    print("1. Creating patient node...")
    query = """
    MERGE (p:Patient {id: $id})
    SET p.name = $name,
        p.age = $age,
        p.gender = $gender,
        p.created_at = datetime($created_at),
        p.emergency_contact = $emergency_contact,
        p.care_circle = $care_circle,
        p.timezone = $timezone
    RETURN p
    """
    result = session.run(query,
        id=patient_data['id'],
        name=patient_data['name'],
        age=patient_data['age'],
        gender=patient_data['gender'],
        created_at=patient_data['created_at'],
        emergency_contact=patient_data.get('emergency_contact'),
        care_circle=patient_data.get('care_circle', []),
        timezone=tz
    )
    print(f"  ✅ Patient created: {patient_data['name']}")
    
    # 2. Link patient to conditions
    print("2. Linking conditions...")
    for condition in patient_data.get('conditions', []):
        query = """
        MATCH (p:Patient {id: $patient_id})
        MERGE (c:Condition {name: $condition_name})
        ON CREATE SET c.description = ''
        WITH p, c
        MERGE (p)-[r:HAS_CONDITION]->(c)
        SET r.diagnosed_date = datetime($diagnosed_date),
            r.severity = $severity,
            r.notes = $notes
        RETURN c.name as condition
        """
        result = session.run(query,
            patient_id=patient_data['id'],
            condition_name=condition.get('name'),
            diagnosed_date=condition.get('diagnosed_date'),
            severity=condition.get('severity', 'moderate'),
            notes=condition.get('notes', '')
        )
        record = result.single()
        if record:
            print(f"  ✅ Linked condition: {record['condition']}")
            
    # 3. Link patient to medications
    print("3. Linking medications...")
    for medication in patient_data.get('medications', []):
        query = """
        MATCH (p:Patient {id: $patient_id})
        MERGE (m:Medication {name: $med_name})
        ON CREATE SET m.generic_name = $generic_name,
                      m.dosage = $dosage,
                      m.frequency = $frequency,
                      m.route = $route,
                      m.purpose = $purpose
        MERGE (p)-[r:TAKES]->(m)
        SET r.start_date = datetime($start_date),
            r.time_schedule = $time_schedule,
            r.prescribing_doctor = $prescribing_doctor,
            r.dosage = $dosage, r.frequency = $frequency, r.purpose = $purpose,
            r.active = true, r.confirm = 'yes', r.effective_from = $effective_from
        RETURN m.name as medication
        """
        result = session.run(query,
            patient_id=patient_data['id'],
            med_name=medication['name'],
            generic_name=medication.get('generic_name', medication['name']),
            dosage=medication.get('dosage', ''),
            frequency=medication.get('frequency', ''),
            route=medication.get('route', 'oral'),
            purpose=medication.get('purpose', ''),
            start_date=medication['start_date'],
            time_schedule=medication.get('time_schedule', []),
            prescribing_doctor=medication.get('prescribing_doctor', ''),
            effective_from=effective_from
        )
        record = result.single()
        if record:
            print(f"  ✅ Linked medication: {record['medication']}")
            
    # 4. Create historical symptoms
    print("4. Creating historical symptoms...")
    for symptom in patient_data.get('historical_symptoms', []):
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (s:Symptom {
            name: $name,
            severity: $severity,
            timestamp: datetime({datetime: localdatetime($timestamp), timezone: $tz}),
            duration: $duration,
            description: $description,
            context: $context
        })
        CREATE (p)-[r:EXPERIENCED {
            date: datetime($timestamp),
            severity: $severity
        }]->(s)
        """
        if symptom.get('related_medication'):
            query += """
            WITH s, p
            MATCH (m:Medication {name: $related_medication})<-[:TAKES]-(p)
            CREATE (s)-[:POSSIBLY_CAUSED_BY]->(m)
            """
        query += " RETURN s.name as symptom"
        
        result = session.run(query,
            patient_id=patient_data['id'],
            name=symptom['name'],
            severity=symptom['severity'],
            tz=tz,
            timestamp=symptom['timestamp'][:19],
            duration=symptom.get('duration', ''),
            description=symptom.get('description', ''),
            context=symptom.get('context', ''),
            related_medication=symptom.get('related_medication')
        )
        record = result.single()
        if record:
            print(f"  ✅ Created symptom: {record['symptom']}")
            
    # 5. Create historical events
    print("5. Creating historical events...")
    for event in patient_data.get('historical_events', []):
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (e:Event {
            type: $type,
            description: $description,
            timestamp: datetime({datetime: localdatetime($timestamp), timezone: $tz}),
            alert_level: $alert_level,
            metadata: $metadata
        })
        CREATE (p)-[:HAS_EVENT]->(e)
        RETURN e.type as event_type
        """
        result = session.run(query,
            patient_id=patient_data['id'],
            type=event['type'],
            description=event['description'],
            tz=tz,
            timestamp=event['timestamp'][:19],
            alert_level=event.get('alert_level', 'low'),
            metadata=json.dumps(event.get('metadata', {}))
        )
        record = result.single()
        if record:
            print(f"  ✅ Created event: {record['event_type']}")

    load_recent_activity(session, patient_data)


def seed_all_patients():
    """Load all demo patient JSON files."""
    print("=" * 60)
    print("Seeding ALL Demo Patient Data")
    print("=" * 60)
    
    # Connect to Neo4j
    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password)
    )
    
    try:
        with driver.session() as session:
            result = session.run("RETURN 1 AS num")
            result.single()
            print("✅ Connected to Neo4j successfully")
            
            # Find all demo patient files
            data_dir = Path(__file__).parent
            json_files = ["demo_patient.json", "demo_patient_2.json"]
            
            for file_name in json_files:
                file_path = data_dir / file_name
                if file_path.exists():
                    with open(file_path, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        load_patient(session, data['patient'])
                else:
                    print(f"⚠️ Could not find {file_name}")
                    
        print("\n" + "=" * 60)
        print("✅ Demo data seeded successfully!")
        print("=" * 60)
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error seeding data: {e}")
        import traceback
        traceback.print_exc()
        return False
        
    finally:
        driver.close()
        print("\nNeo4j connection closed")

if __name__ == "__main__":
    success = seed_all_patients()
    sys.exit(0 if success else 1)
