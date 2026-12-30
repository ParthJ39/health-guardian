// ================================================================
// Family Health Guardian - Neo4j Graph Schema
// ================================================================
// This file defines the complete graph schema including:
// - Node labels and properties
// - Relationship types
// - Constraints for data integrity
// - Indexes for query performance
// ================================================================

// ==================== NODE CONSTRAINTS ====================

// Patient node - unique ID constraint
CREATE CONSTRAINT patient_id_unique IF NOT EXISTS
FOR (p:Patient) REQUIRE p.id IS UNIQUE;

// Medication node - unique name constraint
CREATE CONSTRAINT medication_name_unique IF NOT EXISTS
FOR (m:Medication) REQUIRE m.name IS UNIQUE;

// Condition node - unique name constraint
CREATE CONSTRAINT condition_name_unique IF NOT EXISTS
FOR (c:Condition) REQUIRE c.name IS UNIQUE;

// SideEffect node - unique name constraint
CREATE CONSTRAINT side_effect_name_unique IF NOT EXISTS
FOR (s:SideEffect) REQUIRE s.name IS UNIQUE;

// ==================== INDEXES FOR PERFORMANCE ====================

// Index on patient name for search
CREATE INDEX patient_name_idx IF NOT EXISTS
FOR (p:Patient) ON (p.name);

// Index on medication generic name
CREATE INDEX medication_generic_idx IF NOT EXISTS
FOR (m:Medication) ON (m.generic_name);

// Index on symptom name for queries
CREATE INDEX symptom_name_idx IF NOT EXISTS
FOR (s:Symptom) ON (s.name);

// Index on symptom timestamp for timeline queries
CREATE INDEX symptom_timestamp_idx IF NOT EXISTS
FOR (s:Symptom) ON (s.timestamp);

// Index on event timestamp
CREATE INDEX event_timestamp_idx IF NOT EXISTS
FOR (e:Event) ON (e.timestamp);

// Index on event type for filtering
CREATE INDEX event_type_idx IF NOT EXISTS
FOR (e:Event) ON (e.type);

// ==================== SCHEMA DOCUMENTATION ====================

// Node Labels:
// - Patient: Individual patient profile
//   Properties: id (unique), name, age, gender, created_at, emergency_contact
//
// - Medication: Specific medication
//   Properties: name (unique), generic_name, dosage, frequency, route, purpose
//
// - Condition: Medical condition/diagnosis
//   Properties: name (unique), icd10_code, description
//
// - Symptom: Patient-reported symptom instance
//   Properties: name, severity, timestamp, duration, description, context
//
// - SideEffect: Known medication side effect
//   Properties: name (unique), frequency (common, uncommon, rare), severity
//
// - Event: General health event
//   Properties: type, description, timestamp, alert_level, metadata

// Relationship Types:
// - (:Patient)-[:HAS_CONDITION {diagnosed_date, severity}]->(:Condition)
// - (:Patient)-[:TAKES {start_date, end_date, adherence_rate, time_schedule}]->(:Medication)
// - (:Patient)-[:EXPERIENCED {date, severity}]->(:Symptom)
// - (:Patient)-[:HAS_EVENT]->(:Event)
// - (:Medication)-[:CAUSES {probability, severity}]->(:SideEffect)
// - (:Medication)-[:INTERACTS_WITH {severity, description}]->(:Medication)
// - (:Condition)-[:TREATED_BY]->(:Medication)
// - (:Symptom)-[:POSSIBLY_CAUSED_BY]->(:Medication)
// - (:Symptom)-[:RELATED_TO]->(:SideEffect)

// ==================== INITIAL REFERENCE DATA ====================
// Each statement runs on its own, so nodes are always matched by name here.
// Variables from one statement do not exist in the next.

// Side effects
UNWIND [
    ['Dizziness', 'common', 'moderate'],
    ['Nausea', 'common', 'mild'],
    ['Headache', 'common', 'mild'],
    ['Fatigue', 'common', 'moderate'],
    ['Dry cough', 'common', 'mild'],
    ['Diarrhea', 'common', 'mild'],
    ['Stomach upset', 'common', 'mild'],
    ['Insomnia', 'uncommon', 'moderate'],
    ['Muscle pain', 'common', 'moderate'],
    ['Rash', 'uncommon', 'moderate'],
    ['Constipation', 'common', 'mild'],
    ['Ankle swelling', 'common', 'moderate'],
    ['Drowsiness', 'common', 'mild'],
    ['Confusion', 'uncommon', 'moderate']
] AS row
MERGE (s:SideEffect {name: row[0]})
SET s.frequency = row[1], s.severity = row[2];

// Conditions
UNWIND [
    ['Hypertension', 'I10', 'High blood pressure'],
    ['Type 2 Diabetes', 'E11', 'Diabetes mellitus type 2'],
    ['Heart Disease', 'I25', 'Chronic ischemic heart disease'],
    ['Asthma', 'J45', 'Asthma'],
    ['Arthritis', 'M19', 'Osteoarthritis']
] AS row
MERGE (c:Condition {name: row[0]})
SET c.icd10_code = row[1], c.description = row[2];

// Medications
UNWIND [
    ['Lisinopril', 'Lisinopril', '10mg', 'Once daily', 'Blood pressure control'],
    ['Metformin', 'Metformin HCL', '500mg', 'Twice daily', 'Blood sugar control'],
    ['Simvastatin', 'Simvastatin', '20mg', 'Once daily', 'Cholesterol control'],
    ['Aspirin', 'Acetylsalicylic acid', '81mg', 'Once daily', 'Blood thinner'],
    ['Donepezil', 'Donepezil', '10mg', 'Once daily', 'Cognitive symptoms (Alzheimer\'s)'],
    ['Memantine', 'Memantine', '10mg', 'Twice daily', 'Moderate Alzheimer\'s symptoms'],
    ['Amlodipine', 'Amlodipine', '5mg', 'Once daily', 'Blood pressure control'],
    ['Melatonin', 'Melatonin', '3mg', 'Once daily (as needed)', 'Sleep onset and evening agitation support']
] AS row
MERGE (m:Medication {name: row[0]})
SET m.generic_name = row[1], m.dosage = row[2], m.frequency = row[3],
    m.route = 'oral', m.purpose = row[4];

// Medication -> side effects (demo subset, not a clinical reference)
UNWIND [
    ['Lisinopril', ['Dizziness', 'Dry cough', 'Fatigue', 'Headache']],
    ['Metformin', ['Nausea', 'Diarrhea', 'Stomach upset']],
    ['Simvastatin', ['Muscle pain', 'Headache']],
    ['Aspirin', ['Stomach upset', 'Nausea']],
    ['Donepezil', ['Nausea', 'Diarrhea', 'Insomnia', 'Fatigue', 'Dizziness']],
    ['Memantine', ['Dizziness', 'Headache', 'Constipation', 'Confusion']],
    ['Amlodipine', ['Ankle swelling', 'Dizziness', 'Fatigue', 'Headache']],
    ['Melatonin', ['Drowsiness', 'Headache', 'Dizziness']]
] AS row
MATCH (m:Medication {name: row[0]})
UNWIND row[1] AS effect
MATCH (s:SideEffect {name: effect})
MERGE (m)-[r:CAUSES]->(s)
SET r.probability = s.frequency;

// Interactions, stored in both directions so lookup order does not matter
UNWIND [['Lisinopril', 'Aspirin'], ['Aspirin', 'Lisinopril']] AS pair
MATCH (a:Medication {name: pair[0]}), (b:Medication {name: pair[1]})
MERGE (a)-[r:INTERACTS_WITH]->(b)
SET r.severity = 'moderate',
    r.description = 'Aspirin may reduce the effectiveness of Lisinopril in lowering blood pressure';

// Condition -> treatments
UNWIND [
    ['Hypertension', 'Lisinopril'],
    ['Hypertension', 'Amlodipine'],
    ['Type 2 Diabetes', 'Metformin'],
    ['Heart Disease', 'Aspirin']
] AS row
MATCH (c:Condition {name: row[0]}), (m:Medication {name: row[1]})
MERGE (c)-[:TREATED_BY]->(m);
