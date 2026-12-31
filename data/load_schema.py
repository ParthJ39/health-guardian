"""
Load Neo4j schema from schema.cypher file.
This script executes all Cypher statements to create constraints, indexes,
and initial reference data in the Neo4j database.
"""

import os
import sys
from pathlib import Path
from neo4j import GraphDatabase
from dotenv import load_dotenv

# Add parent directory to path to import from backend
sys.path.append(str(Path(__file__).parent.parent))

from backend.config import get_settings

# Load environment variables
load_dotenv()
settings = get_settings()


def load_schema():
    """Load and execute the schema.cypher file."""
    
    print("=" * 60)
    print("Loading Neo4j Schema for Family Health Guardian")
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
        
        # Read schema file
        schema_file = Path(__file__).parent / "schema.cypher"
        print(f"\nReading schema from: {schema_file}")
        
        with open(schema_file, 'r', encoding='utf-8') as f:
            schema_content = f.read()
        
        # Split into individual statements - remove comments first
        lines = schema_content.split('\n')
        clean_lines = []
        for line in lines:
            # Remove comment lines but keep schema documentation
            if line.strip().startswith('//'):
                continue
            clean_lines.append(line)
        
        clean_content = '\n'.join(clean_lines)
        
        # Split by semicolon and filter
        raw_statements = clean_content.split(';')
        statements = []
        for s in raw_statements:
            s = s.strip()
            if s and len(s) > 5:  # Skip empty or very short statements
                statements.append(s)
        
        print(f"Found {len(statements)} Cypher statements to execute")
        
        # Execute each statement
        with driver.session() as session:
            success_count = 0
            for i, statement in enumerate(statements, 1):
                try:
                    print(f"\n[{i}/{len(statements)}] Executing statement...")
                    # Show first 80 chars of statement
                    preview = statement[:80].replace('\n', ' ')
                    print(f"  {preview}...")
                    
                    session.run(statement).consume()
                    print(f"  ✅ Success")
                    success_count += 1
                    
                except Exception as e:
                    print(f"  ⚠️  Warning: {str(e)[:100]}")
                    # Continue even if some statements fail (e.g., constraint already exists)
                    continue
            
            print(f"\n✅ Executed {success_count}/{len(statements)} statements successfully")
        
        # Dose records, messages and time zones
        from backend.services.care_store import get_care_store
        get_care_store().prepare()

        print("\n" + "=" * 60)
        print("Schema load finished")
        print("=" * 60)
        
        # Show summary
        with driver.session() as session:
            # Count nodes
            result = session.run("MATCH (n) RETURN count(n) as count")
            node_count = result.single()['count']
            
            # Count relationships
            result = session.run("MATCH ()-[r]->() RETURN count(r) as count")
            rel_count = result.single()['count']
            
            print(f"\nDatabase Statistics:")
            print(f"  Nodes: {node_count}")
            print(f"  Relationships: {rel_count}")
        
        return success_count == len(statements)
        
    except Exception as e:
        print(f"\n❌ Error loading schema: {e}")
        return False
        
    finally:
        driver.close()
        print("\nNeo4j connection closed")


if __name__ == "__main__":
    success = load_schema()
    sys.exit(0 if success else 1)
