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

// Create common side effects
MERGE (se1:SideEffect {name: 'Dizziness', frequency: 'common', severity: 'moderate'})
MERGE (se2:SideEffect {name: 'Nausea', frequency: 'common', severity: 'mild'})
MERGE (se3:SideEffect {name: 'Headache', frequency: 'common', severity: 'mild'})
MERGE (se4:SideEffect {name: 'Fatigue', frequency: 'common', severity: 'moderate'})
MERGE (se5:SideEffect {name: 'Dry cough', frequency: 'common', severity: 'mild'})
MERGE (se6:SideEffect {name: 'Diarrhea', frequency: 'common', severity: 'mild'})
MERGE (se7:SideEffect {name: 'Stomach upset', frequency: 'common', severity: 'mild'})
MERGE (se8:SideEffect {name: 'Insomnia', frequency: 'uncommon', severity: 'moderate'})
MERGE (se9:SideEffect {name: 'Muscle pain', frequency: 'common', severity: 'moderate'})
MERGE (se10:SideEffect {name: 'Rash', frequency: 'uncommon', severity: 'moderate'});

// Create common chronic conditions
MERGE (c1:Condition {name: 'Hypertension', icd10_code: 'I10', description: 'High blood pressure'})
MERGE (c2:Condition {name: 'Type 2 Diabetes', icd10_code: 'E11', description: 'Diabetes mellitus type 2'})
MERGE (c3:Condition {name: 'Heart Disease', icd10_code: 'I25', description: 'Chronic ischemic heart disease'})
MERGE (c4:Condition {name: 'Asthma', icd10_code: 'J45', description: 'Asthma'})
MERGE (c5:Condition {name: 'Arthritis', icd10_code: 'M19', description: 'Osteoarthritis'});

// Create common medications with side effects
MERGE (m1:Medication {
    name: 'Lisinopril',
    generic_name: 'Lisinopril',
    dosage: '10mg',
    frequency: 'Once daily',
    route: 'oral',
    purpose: 'Blood pressure control'
})
MERGE (m1)-[:CAUSES {probability: 'common'}]->(se1)  // Dizziness
MERGE (m1)-[:CAUSES {probability: 'common'}]->(se5)  // Dry cough
MERGE (m1)-[:CAUSES {probability: 'common'}]->(se4); // Fatigue

MERGE (m2:Medication {
    name: 'Metformin',
    generic_name: 'Metformin HCL',
    dosage: '500mg',
    frequency: 'Twice daily',
    route: 'oral',
    purpose: 'Blood sugar control'
})
MERGE (m2)-[:CAUSES {probability: 'common'}]->(se2)  // Nausea
MERGE (m2)-[:CAUSES {probability: 'common'}]->(se6)  // Diarrhea
MERGE (m2)-[:CAUSES {probability: 'common'}]->(se7); // Stomach upset

MERGE (m3:Medication {
    name: 'Simvastatin',
    generic_name: 'Simvastatin',
    dosage: '20mg',
    frequency: 'Once daily',
    route: 'oral',
    purpose: 'Cholesterol control'
})
MERGE (m3)-[:CAUSES {probability: 'common'}]->(se9)  // Muscle pain
MERGE (m3)-[:CAUSES {probability: 'common'}]->(se3); // Headache

MERGE (m4:Medication {
    name: 'Aspirin',
    generic_name: 'Acetylsalicylic acid',
    dosage: '81mg',
    frequency: 'Once daily',
    route: 'oral',
    purpose: 'Blood thinner'
})
MERGE (m4)-[:CAUSES {probability: 'common'}]->(se7); // Stomach upset

// Create medication interactions
MERGE (m1)-[:INTERACTS_WITH {
    severity: 'moderate',
    description: 'Aspirin may reduce the effectiveness of Lisinopril in lowering blood pressure'
}]->(m4);

MERGE (m4)-[:INTERACTS_WITH {
    severity: 'moderate',
    description: 'Aspirin may reduce the effectiveness of Lisinopril in lowering blood pressure'
}]->(m1);

// Link conditions to treatments
MERGE (c1)-[:TREATED_BY]->(m1);  // Hypertension -> Lisinopril
MERGE (c2)-[:TREATED_BY]->(m2);  // Diabetes -> Metformin
MERGE (c3)-[:TREATED_BY]->(m4);  // Heart Disease -> Aspirin
