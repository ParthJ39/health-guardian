"""Reload ALZ001 patient with complete data from demo_patient_2.json."""

import sys
import json
from pathlib import Path
from datetime import datetime

sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings
from neo4j import GraphDatabase

settings = get_settings()
driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))

print("\n=== Reloading ALZ001 Patient ===\n")

# Load JSON
json_file = Path(__file__).parent / "demo_patient_2.json"
with open(json_file, 'r', encoding='utf-8') as f:
    data = json.load(f)

patient = data['patient']
patient_id = patient['id']

with driver.session() as session:
    # Delete existing ALZ001 data
    print("[1/5] Deleting old ALZ001 data...")
    session.run("""
        MATCH (p:Patient {id: 'ALZ001'})
        OPTIONAL MATCH (p)-[r]-()
        DELETE r, p
    """)
    print("[OK] Old data deleted")
    
    # Create patient
    print("\n[2/5] Creating patient...")
    session.run("""
        CREATE (p:Patient {
            id: $id,
            name: $name,
            age: $age,
            gender: $gender,
            created_at: datetime($created_at),
            emergency_contact: $emergency_contact
        })
    """,
        id=patient_id,
        name=patient['name'],
        age=patient['age'],
        gender=patient['gender'],
        created_at=patient['created_at'],
        emergency_contact=patient['emergency_contact']
    )
    print(f"[OK] Created patient: {patient['name']}")
    
    # Add conditions
    print("\n[3/5] Adding conditions...")
    for cond in patient['conditions']:
        session.run("""
            MATCH (p:Patient {id: $patient_id})
            MERGE (c:Condition {name: $name})
            SET c.icd10_code = $icd10,
                c.severity = $severity,
                c.diagnosed_date = datetime($diagnosed_date)
            MERGE (p)-[:HAS_CONDITION]->(c)
        """,
            patient_id=patient_id,
            name=cond['name'],
            icd10=cond.get('icd10_code', 'N/A'),
            severity=cond['severity'],
            diagnosed_date=cond['diagnosed_date']
        )
    print(f"[OK] Added {len(patient['conditions'])} conditions")
    
    # Add medications
    print("\n[4/5] Adding medications...")
    for med in patient['medications']:
        session.run("""
            MATCH (p:Patient {id: $patient_id})
            MERGE (m:Medication {name: $name})
            SET m.dosage = $dosage,
                m.frequency = $frequency,
                m.purpose = $purpose
            MERGE (p)-[r:TAKES]->(m)
            SET r.start_date = datetime($start_date)
        """,
            patient_id=patient_id,
            name=med['name'],
            dosage=med['dosage'],
            frequency=med['frequency'],
            purpose=med['purpose'],
            start_date=med['start_date']
        )
    print(f"[OK] Added {len(patient['medications'])} medications")
    
    # Add ALL symptoms
    print("\n[5/5] Adding symptoms...")
    for symptom in patient['historical_symptoms']:
        session.run("""
            MATCH (p:Patient {id: $patient_id})
            CREATE (s:Symptom {
                name: $name,
                severity: $severity,
                timestamp: datetime($timestamp),
                duration: $duration,
                description: $description,
                context: $context
            })
            CREATE (p)-[:EXPERIENCED]->(s)
        """,
            patient_id=patient_id,
            name=symptom['name'],
            severity=symptom['severity'],
            timestamp=symptom['timestamp'],
            duration=symptom.get('duration', 'unknown'),
            description=symptom.get('description', ''),
            context=symptom.get('context', '')
        )
    print(f"[OK] Added {len(patient['historical_symptoms'])} symptoms")
    
    # Add events
    print("\n[6/6] Adding events...")
    for event in patient['historical_events']:
        session.run("""
            MATCH (p:Patient {id: $patient_id})
            CREATE (e:Event {
                type: $type,
                description: $description,
                timestamp: datetime($timestamp),
                alert_level: $alert_level,
                metadata: $metadata
            })
            CREATE (p)-[:HAS_EVENT]->(e)
        """,
            patient_id=patient_id,
            type=event['type'],
            description=event['description'],
            timestamp=event['timestamp'],
            alert_level=event.get('alert_level', 'low'),
            metadata=str(event.get('metadata', {}))
        )
    print(f"[OK] Added {len(patient['historical_events'])} events")

print("\n=== RELOAD COMPLETE ===")
print(f"Patient: {patient['name']} (ID: {patient_id})")
print(f"  - Conditions: {len(patient['conditions'])}")
print(f"  - Medications: {len(patient['medications'])}")
print(f"  - Symptoms: {len(patient['historical_symptoms'])}")
print(f"  - Events: {len(patient['historical_events'])}")

driver.close()
