"""
Seed demo patient data into Neo4j database.
Loads the demo patient from demo_patient.json and creates all
necessary nodes and relationships in the graph.
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime
from neo4j import GraphDatabase
from dotenv import load_dotenv

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings

# Load environment
load_dotenv()
settings = get_settings()


def seed_demo_data():
    """Load demo patient data into Neo4j."""
    
    print("=" * 60)
    print("Seeding Demo Patient Data")
    print("=" * 60)
    
    # Connect to Neo4j
    print(f"\nConnecting to Neo4j at {settings.neo4j_uri}...")
    driver = GraphDatabase.driver(
        settings.neo4j_uri,
        auth=(settings.neo4j_user, settings.neo4j_password)
    )
    
    try:
        # Verify connection
        with driver.session() as session:
            result = session.run("RETURN 1 AS num")
            result.single()
            print("✅ Connected to Neo4j successfully")
        
        # Load demo patient JSON
        demo_file = Path(__file__).parent / "demo_patient.json"
        print(f"\nLoading demo data from: {demo_file}")
        
        with open(demo_file, 'r', encoding='utf-8') as f:
            data = json.load(f)
        
        patient_data = data['patient']
        print(f"✅ Loaded data for patient: {patient_data['name']}")
        
        with driver.session() as session:
            # 1. Create patient node
            print("\n1. Creating patient node...")
            query = """
            MERGE (p:Patient {id: $id})
            SET p.name = $name,
                p.age = $age,
                p.gender = $gender,
                p.created_at = datetime($created_at),
                p.emergency_contact = $emergency_contact
            RETURN p
            """
            result = session.run(query,
                id=patient_data['id'],
                name=patient_data['name'],
                age=patient_data['age'],
                gender=patient_data['gender'],
                created_at=patient_data['created_at'],
                emergency_contact=patient_data.get('emergency_contact')
            )
            print(f"  ✅ Patient created: {patient_data['name']}")
            
            # 2. Link patient to conditions
            print("\n2. Linking conditions...")
            for condition in patient_data['conditions']:
                # First check if condition exists, if not create it
                query = """
                MATCH (p:Patient {id: $patient_id})
                MERGE (c:Condition {name: $condition_name})
                ON CREATE SET c.icd10_code = $icd10_code,
                              c.description = $condition_name
                MERGE (p)-[r:HAS_CONDITION]->(c)
                SET r.diagnosed_date = datetime($diagnosed_date),
                    r.severity = $severity,
                    r.notes = $notes
                RETURN c.name as condition
                """
                result = session.run(query,
                    patient_id=patient_data['id'],
                    condition_name=condition['name'],
                    icd10_code=condition.get('icd10_code', ''),
                    diagnosed_date=condition['diagnosed_date'],
                    severity=condition['severity'],
                    notes=condition.get('notes', '')
                )
                record = result.single()
                if record:
                    print(f"  ✅ Linked condition: {record['condition']}")
                else:
                    print(f"  ⚠️  Could not link condition: {condition['name']}")
            
            # 3. Link patient to medications
            print("\n3. Linking medications...")
            for medication in patient_data['medications']:
                # Create medication if doesn't exist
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
                    r.prescribing_doctor = $prescribing_doctor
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
                    time_schedule=medication['time_schedule'],
                    prescribing_doctor=medication.get('prescribing_doctor', '')
                )
                record = result.single()
                if record:
                    print(f"  ✅ Linked medication: {record['medication']}")
                else:
                    print(f"  ⚠️  Could not link medication: {medication['name']}")
            
            # 4. Create historical symptoms
            print("\n4. Creating historical symptoms...")
            for symptom in patient_data['historical_symptoms']:
                query = """
                MATCH (p:Patient {id: $patient_id})
                CREATE (s:Symptom {
                    name: $name,
                    severity: $severity,
                    timestamp: datetime($timestamp),
                    duration: $duration,
                    description: $description,
                    context: $context
                })
                CREATE (p)-[r:EXPERIENCED {
                    date: datetime($timestamp),
                    severity: $severity
                }]->(s)
                """
                
                # Add relationship to medication if specified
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
                    timestamp=symptom['timestamp'],
                    duration=symptom.get('duration', ''),
                    description=symptom.get('description', ''),
                    context=symptom.get('context', ''),
                    related_medication=symptom.get('related_medication')
                )
                record = result.single()
                print(f"  ✅ Created symptom: {record['symptom']}")
            
            # 5. Create historical events
            print("\n5. Creating historical events...")
            for event in patient_data['historical_events']:
                query = """
                MATCH (p:Patient {id: $patient_id})
                CREATE (e:Event {
                    type: $type,
                    description: $description,
                    timestamp: datetime($timestamp),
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
                    timestamp=event['timestamp'],
                    alert_level=event['alert_level'],
                    metadata=json.dumps(event['metadata'])
                )
                record = result.single()
                print(f"  ✅ Created event: {record['event_type']}")
        
        print("\n" + "=" * 60)
        print("✅ Demo data seeded successfully!")
        print("=" * 60)
        
        # Show statistics
        with driver.session() as session:
            # Patient info
            query = """
            MATCH (p:Patient {id: $patient_id})
            OPTIONAL MATCH (p)-[:HAS_CONDITION]->(c:Condition)
            OPTIONAL MATCH (p)-[:TAKES]->(m:Medication)
            OPTIONAL MATCH (p)-[:EXPERIENCED]->(s:Symptom)
            OPTIONAL MATCH (p)-[:HAS_EVENT]->(e:Event)
            RETURN p.name as name,
                   count(DISTINCT c) as conditions,
                   count(DISTINCT m) as medications,
                   count(DISTINCT s) as symptoms,
                   count(DISTINCT e) as events
            """
            result = session.run(query, patient_id=patient_data['id'])
            record = result.single()
            
            print(f"\nPatient: {record['name']}")
            print(f"  Conditions: {record['conditions']}")
            print(f"  Medications: {record['medications']}")
            print(f"  Symptoms logged: {record['symptoms']}")
            print(f"  Events: {record['events']}")
        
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
    success = seed_demo_data()
    sys.exit(0 if success else 1)
