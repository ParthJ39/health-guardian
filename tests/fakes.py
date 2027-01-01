"""Stand-ins for Neo4j and the clock, with the same interface as the real ones."""
import copy
import json
from datetime import datetime, timedelta, timezone


class Clock:
    def __init__(self, text="2026-12-31T07:00:00+05:30"):
        self.at = datetime.fromisoformat(text).astimezone(timezone.utc)

    def __call__(self):
        return self.at

    def set(self, text):
        self.at = datetime.fromisoformat(text).astimezone(timezone.utc)

    def forward(self, **kw):
        self.at += timedelta(**kw)


class MemoryStore:
    def __init__(self):
        self._patients, self._meds, self._nodes, self._entries = {}, {}, {}, {}

    # test setup
    def add_patient(self, pid="P1", name="Robert Johnson", **more):
        self._patients[pid] = {"id": pid, "name": name, "timezone": "Asia/Kolkata", "care_circle": ["Linda", "Kevin"], **more}
        self._meds[pid] = {}
        return self._patients[pid]

    def has_medicine(self, pid="P1", name="Metformin", times=("08:00",), **more):
        self._meds[pid][name] = {"name": name, "dosage": "500mg", "time_schedule": list(times),
                                 "effective_from": "2026-12-31T00:00:00+00:00", "confirm": "yes", **more}

    def add_medicine(self, pid, data):
        self._meds[pid][data["name"]] = copy.deepcopy(data)
        return copy.deepcopy(data)

    # the CareStore interface
    def patients(self):
        return [copy.deepcopy(p) for p in self._patients.values()]

    def patient(self, pid):
        return copy.deepcopy(self._patients.get(pid))

    def update_patient(self, pid, changes):
        self._patients[pid].update(changes)
        return self.patient(pid)

    def medicines(self, pid):
        return copy.deepcopy(list(self._meds.get(pid, {}).values()))

    def set_medicine(self, pid, name, changes):
        if name not in self._meds.get(pid, {}):
            return None
        self._meds[pid][name].update(changes)
        return copy.deepcopy(self._meds[pid][name])

    def create(self, label, props):
        if (label, props["id"]) in self._nodes:
            return False
        self._nodes[label, props["id"]] = copy.deepcopy(props)
        return True

    def get(self, label, node_id):
        return copy.deepcopy(self._nodes.get((label, node_id)))

    def find(self, label, since=None, **equal):
        return [copy.deepcopy(n) for (lb, _), n in self._nodes.items() if lb == label
                and all(k in n and n[k] == v for k, v in equal.items()) and (not since or (n.get(since[0]) or "") >= since[1])]

    def update(self, label, node_id, changes, **expect):
        node = self._nodes.get((label, node_id))
        if node is None or any(node.get(k) != v for k, v in expect.items()):
            return None
        node.update(copy.deepcopy(changes))
        return copy.deepcopy(node)

    def delete(self, label, node_id):
        self._nodes.pop((label, node_id), None)

    def save_dose(self, dose, entry):
        line = self.entry_step("Event", dose["patient_id"], entry) if entry else None  # may fail: then nothing is saved
        self._nodes["Dose", dose["id"]].update(copy.deepcopy(dose))
        self._entries.pop((dose["patient_id"], f"dose:{dose['id']}"), None)
        if line:
            self._entries[dose["patient_id"], entry["id"]] = line

    def put_entry(self, label, pid, props):
        self._entries[pid, props["id"]] = self.entry_step(label, pid, props)

    def entry_step(self, label, pid, props):
        props = copy.deepcopy(props)
        if isinstance(props.get("metadata"), dict):
            props["metadata"] = json.dumps(props["metadata"])
        return {**props, "kind": label}

    def entries(self, pid, **equal):
        return sorted((copy.deepcopy(e) for (p, _), e in self._entries.items() if p == pid and all(e.get(k) == v for k, v in equal.items())),
                      key=lambda e: e["timestamp"])

    def remove_entry(self, pid, entry_id):
        self._entries.pop((pid, entry_id), None)

    def put_prescription(self, props, medicines):
        self._nodes["Prescription", props["id"]] = copy.deepcopy({**props, "medicines": medicines})

    def prescriptions(self, pid):
        return sorted(self.find("Prescription", patient_id=pid), key=lambda p: (p["date"], p["at"]), reverse=True)

    def remove_prescription(self, prescription_id):
        self.delete("Prescription", prescription_id)
