"""Neo4j reads and writes for doses, messages, contacts, prompts, sent alerts and prescriptions.

Deliberately small: a few general operations on labelled nodes that belong to a patient. The same
interface has an in-memory twin in tests/fakes.py, so rules and timing are tested without Neo4j.
"""

import json
import logging
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

from backend.config import get_settings
from backend.core.clock import local_day, zone
from backend.services.neo4j_service import get_neo4j_service, serialize_neo4j_types

logger = logging.getLogger(__name__)

# label -> relationship from the Patient that owns it
OWNED = {
    "Dose": "HAS_DOSE", "Message": "HAS_MESSAGE", "Contact": "REACHED_BY", "Prompt": "HAS_PROMPT",
    "Outbox": "HAS_NOTICE", "Prescription": "HAS_PRESCRIPTION", "Question": "HAS_QUESTION",
}
ENTRY_LABELS = {"Symptom": "EXPERIENCED", "Event": "HAS_EVENT"}
REMOVE_ENTRY = "MATCH (:Patient {id: $pid})-[:HAS_EVENT|EXPERIENCED]->(n {id: $id}) DETACH DELETE n"


class CareStore:
    def __init__(self, neo4j=None):
        self.neo4j = neo4j or get_neo4j_service()

    def _run(self, query: str, **params) -> List[Dict[str, Any]]:
        with self.neo4j.driver.session() as session:
            return [serialize_neo4j_types(r.data()) for r in session.run(query, **params)]

    def _run_together(self, steps: Callable[[], Iterator[Tuple[str, Dict]]]) -> None:
        """Several queries in one transaction: all of them happen, or none."""
        def work(tx):
            for query, params in steps():
                tx.run(query, **params).consume()
        with self.neo4j.driver.session() as session:
            session.execute_write(work)

    # ---------- setup ----------

    def prepare(self) -> None:
        """Constraints, and a one-time repair of times saved before patients had a time zone."""
        for label in OWNED:
            self._run(f"CREATE CONSTRAINT {label.lower()}_id_unique IF NOT EXISTS FOR (n:{label}) REQUIRE n.id IS UNIQUE")
        self._run("CREATE CONSTRAINT doctor_id_unique IF NOT EXISTS FOR (d:Doctor) REQUIRE d.id IS UNIQUE")
        self._run("CREATE INDEX dose_patient_status IF NOT EXISTS FOR (d:Dose) ON (d.patient_id, d.status)")
        self._run("CREATE INDEX dose_patient_date IF NOT EXISTS FOR (d:Dose) ON (d.patient_id, d.date)")
        tz = get_settings().default_timezone
        old = [r["id"] for r in self._run("MATCH (p:Patient) WHERE p.timezone IS NULL RETURN p.id AS id")]
        for pid in old:
            # Until now local time was saved with a UTC label. Keep the clock time, fix the label.
            self._run("""
                MATCH (p:Patient {id: $pid})-[:HAS_EVENT|EXPERIENCED]->(n)
                WHERE n.timestamp IS NOT NULL
                SET n.timestamp = datetime({datetime: localdatetime(n.timestamp), timezone: $tz})
            """, pid=pid, tz=tz)
            self._run("MATCH (p:Patient {id: $pid}) SET p.timezone = $tz", pid=pid, tz=tz)
        # Medicines entered before dose records existed start being tracked today.
        now = datetime.now(timezone.utc)
        start = datetime.combine(datetime.fromisoformat(local_day(now, tz)), datetime.min.time(), tzinfo=zone(tz))
        self._run("MATCH (:Patient)-[r:TAKES]->() WHERE r.effective_from IS NULL SET r.effective_from = $start",
                  start=start.astimezone(timezone.utc).isoformat())

    # ---------- patients and medicines ----------

    def patients(self) -> List[Dict]:
        return [r["p"] for r in self._run("MATCH (p:Patient) RETURN properties(p) AS p ORDER BY p.name")]

    def patient(self, patient_id: str) -> Optional[Dict]:
        rows = self._run("MATCH (p:Patient {id: $id}) RETURN properties(p) AS p", id=patient_id)
        return rows[0]["p"] if rows else None

    def update_patient(self, patient_id: str, changes: Dict) -> Optional[Dict]:
        rows = self._run("MATCH (p:Patient {id: $id}) SET p += $changes RETURN properties(p) AS p", id=patient_id, changes=changes)
        return rows[0]["p"] if rows else None

    def medicines(self, patient_id: str) -> List[Dict]:
        return self.neo4j.get_medications(patient_id)

    def add_medicine(self, patient_id: str, data: Dict) -> Optional[Dict]:
        return self.neo4j.add_medication(patient_id, data)

    def set_medicine(self, patient_id: str, name: str, changes: Dict) -> Optional[Dict]:
        """Change how THIS patient takes a medicine. Never touches the shared medicine."""
        rows = self._run("""
            MATCH (:Patient {id: $pid})-[r:TAKES]->(m:Medication {name: $name})
            SET r += $changes RETURN properties(m) AS m, properties(r) AS r
        """, pid=patient_id, name=name, changes=changes)
        return {**rows[0]["m"], **rows[0]["r"]} if rows else None

    # ---------- nodes owned by a patient ----------

    def create(self, label: str, props: Dict) -> bool:
        """Create once. Returns False if a node with this id already exists."""
        rel = OWNED[label]
        rows = self._run(f"""
            MATCH (p:Patient {{id: $pid}})
            OPTIONAL MATCH (old:{label} {{id: $id}})
            WITH p, old IS NULL AS is_new
            MERGE (n:{label} {{id: $id}})
            ON CREATE SET n = $props
            MERGE (p)-[:{rel}]->(n)
            RETURN is_new
        """, pid=props["patient_id"], id=props["id"], props=props)
        if rows and label == "Dose":
            self._run("""
                MATCH (d:Dose {id: $id}), (m:Medication {name: $medicine}) MERGE (d)-[:OF]->(m)
            """, id=props["id"], medicine=props["medicine"])
        return bool(rows and rows[0]["is_new"])

    def get(self, label: str, node_id: str) -> Optional[Dict]:
        assert label in OWNED
        rows = self._run(f"MATCH (n:{label} {{id: $id}}) RETURN properties(n) AS n", id=node_id)
        return rows[0]["n"] if rows else None

    def find(self, label: str, since: Optional[tuple] = None, **equal) -> List[Dict]:
        """Nodes whose properties equal the given values; `since=('date', '2026-12-01')` adds a lower bound."""
        assert label in OWNED
        where = [f"n.{k} = $eq.{k}" for k in equal]
        if since:
            where.append(f"n.{since[0]} >= $since")
        query = f"MATCH (n:{label})" + (f" WHERE {' AND '.join(where)}" if where else "") + " RETURN properties(n) AS n"
        return [r["n"] for r in self._run(query, eq=equal, since=since[1] if since else None)]

    def update(self, label: str, node_id: str, changes: Dict, **expect) -> Optional[Dict]:
        """Change a node only if it still has the expected values. None means it did not."""
        assert label in OWNED
        where = " AND ".join(f"n.{k} = $expect.{k}" for k in expect)
        rows = self._run(f"MATCH (n:{label} {{id: $id}}) {'WHERE ' + where if where else ''} SET n += $changes RETURN properties(n) AS n",
                         id=node_id, changes=changes, expect=expect)
        return rows[0]["n"] if rows else None

    def delete(self, label: str, node_id: str) -> None:
        assert label in OWNED
        self._run(f"MATCH (n:{label} {{id: $id}}) DETACH DELETE n", id=node_id)

    def save_dose(self, dose: Dict, entry: Optional[Dict]) -> None:
        """A dose and its line in the care feed, together. No entry removes the line."""
        def steps():
            yield "MATCH (d:Dose {id: $id}) SET d += $dose", {"id": dose["id"], "dose": dose}
            if entry:
                yield self.entry_step("Event", dose["patient_id"], entry)
            else:
                yield REMOVE_ENTRY, {"pid": dose["patient_id"], "id": f"dose:{dose['id']}"}
        self._run_together(steps)

    # ---------- the medicine trail ----------

    def put_prescription(self, props: Dict, medicines: List[Dict]) -> None:
        """Doctor -WROTE-> Prescription -LISTS-> Medication. The dose written on it sits on LISTS, not on the shared medicine."""
        self._run("""
            MATCH (p:Patient {id: $pid})
            CREATE (rx:Prescription) SET rx = $props
            MERGE (p)-[:HAS_PRESCRIPTION]->(rx)
            MERGE (d:Doctor {id: $doctor_id}) ON CREATE SET d.name = $doctor
            MERGE (d)-[:WROTE]->(rx)
            WITH rx
            UNWIND $medicines AS line
            MERGE (m:Medication {name: line.name})
            CREATE (rx)-[r:LISTS]->(m) SET r = line
        """, pid=props["patient_id"], props=props, doctor_id=props["doctor_id"], doctor=props["doctor"], medicines=medicines)

    def prescriptions(self, patient_id: str) -> List[Dict]:
        rows = self._run("""
            MATCH (:Patient {id: $pid})-[:HAS_PRESCRIPTION]->(rx) OPTIONAL MATCH (rx)-[r:LISTS]->(:Medication)
            WITH rx, r ORDER BY r.position
            RETURN properties(rx) AS rx, [x IN collect(r) | properties(x)] AS medicines ORDER BY rx.date DESC, rx.at DESC
        """, pid=patient_id)
        return [{**r["rx"], "medicines": r["medicines"]} for r in rows]

    def remove_prescription(self, prescription_id: str) -> None:
        self._run("MATCH (rx:Prescription {id: $id}) OPTIONAL MATCH (d:Doctor)-[:WROTE]->(rx) DETACH DELETE rx "
                  "WITH d WHERE d IS NOT NULL AND NOT (d)-[:WROTE]->() DELETE d", id=prescription_id)

    # ---------- entries shown in the care feed ----------

    def put_entry(self, label: str, patient_id: str, props: Dict) -> None:
        """Create or replace a Symptom or Event. `timestamp` must carry its offset."""
        query, params = self.entry_step(label, patient_id, props)
        self._run(query, **params)

    def entry_step(self, label: str, patient_id: str, props: Dict) -> Tuple[str, Dict]:
        rel = ENTRY_LABELS[label]
        props = {**props}
        stamp = props.pop("timestamp")
        if isinstance(props.get("metadata"), dict):
            props["metadata"] = json.dumps(props["metadata"])
        return f"""
            MATCH (p:Patient {{id: $pid}})
            MERGE (n:{label} {{id: $id}})
            SET n = $props, n.timestamp = datetime($stamp)
            MERGE (p)-[:{rel}]->(n)
            WITH n
            OPTIONAL MATCH (m:Message {{id: $message_id}})
            FOREACH (_ IN CASE WHEN m IS NULL THEN [] ELSE [1] END | MERGE (n)-[:FROM]->(m))
        """, {"pid": patient_id, "id": props["id"], "props": props, "stamp": stamp, "message_id": props.get("message_id") or ""}

    def entries(self, patient_id: str, **equal) -> List[Dict]:
        where = " AND ".join(f"n.{k} = $eq.{k}" for k in equal)
        return [{**r["n"], "kind": r["kind"]} for r in self._run(
            f"MATCH (:Patient {{id: $pid}})-[:HAS_EVENT|EXPERIENCED]->(n) {'WHERE ' + where if where else ''} "
            "RETURN properties(n) AS n, labels(n)[0] AS kind ORDER BY n.timestamp", pid=patient_id, eq=equal)]

    def remove_entry(self, patient_id: str, entry_id: str) -> None:
        self._run(REMOVE_ENTRY, pid=patient_id, id=entry_id)


_store: Optional[CareStore] = None


def get_care_store() -> CareStore:
    global _store
    if _store is None:
        _store = CareStore()
    return _store
