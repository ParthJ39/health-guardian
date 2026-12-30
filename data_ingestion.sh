#!/bin/bash

echo "============================================================"
echo "Health Guardian - Data Ingestion Pipeline"
echo "============================================================"

# Ensure the script stops if any command fails
set -e

echo "[1/2] Loading Neo4j Schema Constraints ($ python data/load_schema.py)..."
python data/load_schema.py
echo ""

echo "[2/2] Seeding Patient Data JSONs ($ python data/seed_all_patients.py)..."
python data/seed_all_patients.py
echo ""

echo "============================================================"
echo "✅ Data Ingestion Complete!"
echo "============================================================"
