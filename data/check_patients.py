"""Quick script to load just the second patient and check Neo4j."""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings
from neo4j import GraphDatabase

settings = get_settings()
driver = GraphDatabase.driver(settings.neo4j_uri, auth=(settings.neo4j_user, settings.neo4j_password))

print("\n=== Checking existing patients in Neo4j ===")
with driver.session() as session:
    result = session.run("MATCH (p:Patient) RETURN p.id as id, p.name as name")
    patients = list(result)
    
    if patients:
        print(f"Found {len(patients)} patients:")
        for p in patients:
            print(f"  - {p['id']}: {p['name']}")
    else:
        print("No patients found in database")

driver.close()
print("\nDone!")
