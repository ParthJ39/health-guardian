"""
Load demo patient data into Neo4j.
Loads multiple patient profiles for demonstration.
"""

import os
import sys
import json
from pathlib import Path
from neo4j import GraphDatabase
from dotenv import load_dotenv
from datetime import datetime

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings

# Load environment variables
load_dotenv()
settings = get_settings()


def load_patient_from_json(driver, json_file):
    """Load a single patient profile from JSON file."""
    
    print(f"\n{'='*60}")
    print(f"Loading patient from: {json_file.name}")
    print(f"{'='*60}")
    
    # Read JSON file
    with open(json_file, 'r', encoding='utf-8') as f:
        data = json.load(f)
    
    patient = data['patient']
    patient_id = patient['id']
    
    with driver.session() as session:
        # 1. Create Patient node
        # Handle both flat and nested demographics structure
        if 'demographics' in patient:
            # Nested structure (ALZ001)
            name = patient['demographics']['name']
            age = patient['demographics']['age']
            gender = patient['demographics']['gender']
            phone = patient.get('emergency_contacts', [{}])[0].get('phone', 'N/A')
        else:
            # Flat structure (PAT001)
            name = patient.get('name', 'Unknown')
            age = patient.get('age', 0)
            gender = patient.get('gender', 'Unknown')
            phone = patient.get('emergency_contact', 'N/A')
        
        print(f"\n[OK] Creating patient: {name} ({patient_id})")
        
        session.run("""
            MERGE (p:Patient {id: $id})
            SET p.name = $name,
                p.age = $age,
                p.gender = $gender,
                p.created_at = datetime($created_at),
                p.emergency_contact = $emergency_contact
        """, 
            id=patient_id,
            name=name,
            age=age,
            gender=gender,
            created_at=patient.get('created_at', datetime.now().isoformat()),
            emergency_contact=phone
        )
        
        # 2. Load Conditions
        print(f"  Adding {len(patient.get('diagnoses', []))} conditions...")
        for cond in patient.get('diagnoses', []):
            session.run("""
                MATCH (p:Patient {id: $patient_id})
                MERGE (c:Condition {name: $name})
                SET c.icd10_code = $icd10_code,
                    c.description = $notes,
                    c.severity = $severity,
                    c.diagnosed_date = datetime($diagnosed_date)
                MERGE (p)-[r:HAS_CONDITION]->(c)
                SET r.since = datetime($diagnosed_date)
            """,
                patient_id=patient_id,
                name=cond['name'],
                icd10_code=cond.get('icd10_code', 'N/A'),
                notes=cond.get('notes', ''),
                severity=cond.get('severity', cond.get('stage', 'unknown')),
                diagnosed_date=cond.get('diagnosed_date', datetime.now().isoformat())
            )
        
        # 3. Load Medications
        print(f"  Adding {len(patient.get('medications', []))} medications...")
        for med in patient.get('medications', []):
            session.run("""
                MATCH (p:Patient {id: $patient_id})
                MERGE (m:Medication {name: $name})
                SET m.generic_name = $generic_name,
                    m.dosage = $dosage,
                    m.frequency = $frequency,
                    m.route = $route,
                    m.purpose = $purpose
                MERGE (p)-[r:TAKES]->(m)
                SET r.start_date = datetime($start_date),
                    r.prescribing_doctor = $doctor,
                    r.active = true
            """,
                patient_id=patient_id,
                name=med['name'],
                generic_name=med.get('generic_name', med['name']),
                dosage=med['dosage'],
                frequency=med['frequency'],
                route=med.get('route', 'oral'),
                purpose=med.get('purpose', ''),
                start_date=med.get('start_date', datetime.now().isoformat()),
                doctor=med.get('prescribing_doctor', 'Unknown')
            )
            
            # Add side effects
            for se in med.get('common_side_effects_to_watch', []):
                session.run("""
                    MATCH (m:Medication {name: $med_name})
                    MERGE (s:SideEffect {name: $se_name})
                    MERGE (m)-[:CAUSES]->(s)
                """,
                    med_name=med['name'],
                    se_name=se
                )
        
        # 4. Load recent symptoms
        print(f"  Adding {len(patient.get('recent_symptoms_log', []))} symptoms...")
        for symptom in patient.get('recent_symptoms_log', []):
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
        
        # 5. Load recent events
        print(f"  Adding {len(patient.get('recent_events', []))} events...")
        for event in patient.get('recent_events', []):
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
        
        print(f"\n✅ {patient['demographics']['name']} profile loaded successfully!")
        
        return patient_id


def main():
    """Load all demo patients."""
    
    print("\n" + "=" * 60)
    print("LOADING DEMO PATIENT DATA")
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
        
        # Find all demo patient JSON files
        data_dir = Path(__file__).parent
        patient_files = sorted(data_dir.glob("demo_patient*.json"))
        
        print(f"\nFound {len(patient_files)} patient files to load")
        
        # Load each patient
        loaded_patients = []
        for json_file in patient_files:
            try:
                patient_id = load_patient_from_json(driver, json_file)
                loaded_patients.append(patient_id)
            except Exception as e:
                print(f"\n❌ Error loading {json_file.name}: {e}")
                continue
        
        # Summary
        print("\n" + "=" * 60)
        print("✅ DEMO DATA LOADED SUCCESSFULLY!")
        print("=" * 60)
        print(f"\nLoaded {len(loaded_patients)} patients:")
        for pid in loaded_patients:
            print(f"  • {pid}")
        
        # Show database stats
        with driver.session() as session:
            result = session.run("MATCH (n) RETURN count(n) as count")
            node_count = result.single()['count']
            
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()['count']
            
            print(f"\nDatabase Statistics:")
            print(f"  Total Nodes: {node_count}")
            print(f"  Total Relationships: {rel_count}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ Error: {e}")
        return False
        
    finally:
        driver.close()
        print("\nNeo4j connection closed")


if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)
