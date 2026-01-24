    
    def add_medication(self, patient_id: str, med_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add a new medication for a patient.
        
        Args:
            patient_id: Patient identifier
            med_data: Medication information
            
        Returns:
            Created medication
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (m:Medication {
            name: $name,
            dosage: $dosage,
            frequency: $frequency,
            purpose: $purpose,
            active: $active
        })
        CREATE (p)-[r:TAKES {
            start_date: datetime($start_date),
            active: $active
        }]->(m)
        RETURN m, r
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, **med_data)
            record = result.single()
            
            if record:
                med = dict(record['m'])
                rel = dict(record['r'])
                med.update(rel)
                return serialize_neo4j_types(med)
            return None
    
    def update_medication(self, patient_id: str, med_name: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        """Update an existing medication.
        
        Args:
            patient_id: Patient identifier
            med_name: Medication name
            updates: Fields to update
            
        Returns:
            Updated medication
        """
        # Build SET clause dynamically
        set_clauses = []
        for key in updates.keys():
            if key != 'active':  # active is on relationship
                set_clauses.append(f"m.{key} = ${key}")
        
        query = f"""
        MATCH (p:Patient {{id: $patient_id}})-[r:TAKES]->(m:Medication {{name: $med_name}})
        SET {', '.join(set_clauses) if set_clauses else ''}
        """ + (", r.active = $active" if 'active' in updates else "") + """
        RETURN m, r
        """
        
        with self.driver.session() as session:
            result = session.run(
                query,
                patient_id=patient_id,
                med_name=med_name,
                **updates
            )
            record = result.single()
            
            if record:
                med = dict(record['m'])
                rel = dict(record['r'])
                med.update(rel)
                return serialize_neo4j_types(med)
            return None
    
    def delete_medication(self, patient_id: str, med_name: str) -> bool:
        """Delete a medication (removes relationship and node if not used elsewhere).
        
        Args:
            patient_id: Patient identifier
            med_name: Medication name
            
        Returns:
            True if deleted, False if not found
        """
        query = """
        MATCH (p:Patient {id: $patient_id})-[r:TAKES]->(m:Medication {name: $med_name})
        DELETE r
        WITH m
        WHERE NOT (m)--()
        DELETE m
        RETURN count(m) as deleted
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, med_name=med_name)
            record = result.single()
            return record is not None
    
    def add_condition(self, patient_id: str, cond_data: Dict[str, Any]) -> Dict[str, Any]:
        """Add a new medical condition for a patient.
        
        Args:
            patient_id: Patient identifier
            cond_data: Condition information
            
        Returns:
            Created condition
        """
        query = """
        MATCH (p:Patient {id: $patient_id})
        CREATE (c:Condition {
            name: $name,
            diagnosed_date: datetime($diagnosed_date),
            severity: $severity,
            status: $status
        })
        CREATE (p)-[r:HAS_CONDITION {
            since: datetime($diagnosed_date)
        }]->(c)
        RETURN c, r
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, **cond_data)
            record = result.single()
            
            if record:
                cond = dict(record['c'])
                return serialize_neo4j_types(cond)
            return None
    
    def delete_condition(self, patient_id: str, cond_name: str) -> bool:
        """Delete a medical condition.
        
        Args:
            patient_id: Patient identifier
            cond_name: Condition name
            
        Returns:
            True if deleted, False if not found
        """
        query = """
        MATCH (p:Patient {id: $patient_id})-[r:HAS_CONDITION]->(c:Condition {name: $cond_name})
        DELETE r, c
        RETURN count(c) as deleted
        """
        
        with self.driver.session() as session:
            result = session.run(query, patient_id=patient_id, cond_name=cond_name)
            record = result.single()
            return record is not None
