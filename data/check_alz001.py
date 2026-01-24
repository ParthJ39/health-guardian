"""Check what data exists in Neo4j for ALZ001 patient."""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings
from neo4j import GraphDatabase
import json

settings = get_settings()
driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))

print("\n=== ALZ001 Patient Data in Neo4j ===\n")

with driver.session() as session:
    # Check patient exists
    result = session.run("MATCH (p:Patient {id: 'ALZ001'}) RETURN p")
    patient = result.single()
    
    if patient:
        print(f"[OK] Patient found: {dict(patient['p'])}\n")
    else:
        print("[ERROR] Patient ALZ001 not found!")
        driver.close()
        exit()
    
    # Count medications
    result = session.run("""
        MATCH (p:Patient {id: 'ALZ001'})-[:TAKES]->(m:Medication)
        RETURN m.name as name
    """)
    meds = list(result)
    print(f"Medications ({len(meds)}):")
    for m in meds:
        print(f"  - {m['name']}")
    
    # Count conditions
    result = session.run("""
        MATCH (p:Patient {id: 'ALZ001'})-[:HAS_CONDITION]->(c:Condition)
        RETURN c.name as name
    """)
    conds = list(result)
    print(f"\nConditions ({len(conds)}):")
    for c in conds:
        print(f"  - {c['name']}")
    
    # Count symptoms
    result = session.run("""
        MATCH (p:Patient {id: 'ALZ001'})-[:EXPERIENCED]->(s:Symptom)
        RETURN s.name as name, s.timestamp as timestamp, s.severity as severity
        ORDER BY s.timestamp DESC
    """)
    symptoms = list(result)
    print(f"\nSymptoms ({len(symptoms)}):")
    for s in symptoms:
        print(f"  - {s['name']} ({s['severity']}) at {s['timestamp']}")
    
    # Count events
    result = session.run("""
        MATCH (p:Patient {id: 'ALZ001'})-[:HAS_EVENT]->(e:Event)
        RETURN e.type as type, e.description as desc
        ORDER BY e.timestamp DESC
    """)
    events = list(result)
    print(f"\nEvents ({len(events)}):")
    for e in events:
        print(f"  - {e['type']}: {e['desc']}")

driver.close()
print("\nDone!")
