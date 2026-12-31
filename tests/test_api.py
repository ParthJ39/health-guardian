"""The HTTP routes, on real Neo4j with a throwaway patient. The app is called in-process; no server is started."""
import uuid

import pytest

pytestmark = pytest.mark.neo4j


@pytest.fixture(scope="module")
def client():
    try:
        from fastapi.testclient import TestClient
        from backend.main import app
    except Exception as e:
        pytest.skip(f"Neo4j or .env is not ready: {type(e).__name__}")
    # Not used as a context manager: start-up work (background jobs) stays off in tests.
    yield TestClient(app)


@pytest.fixture
def pid(client):
    from backend.services.care_store import get_care_store
    pid = f"TEST-{uuid.uuid4().hex[:8]}"
    r = client.post("/api/patient", json={"id": pid, "name": "Test Person", "age": 70, "gender": "Other", "care_circle": ["Linda"]})
    assert r.status_code == 200, r.text
    yield pid
    store = get_care_store()
    store._run("MATCH (p:Patient {id: $id}) OPTIONAL MATCH (p)-[]->(n) WHERE NOT n:Medication AND NOT n:Condition DETACH DELETE n, p", id=pid)
    store._run("MATCH (m:Medication) WHERE m.name STARTS WITH 'Zz' DETACH DELETE m")
    store._run("MATCH (c:Condition) WHERE c.name STARTS WITH 'Zz' DETACH DELETE c")


def add(client, pid, name="Zztest", **more):
    body = {"name": name, "dosage": "5mg", "frequency": "", "purpose": "", "time_schedule": ["00:00", "23:59"], **more}
    return client.post(f"/api/patient/{pid}/medications", json=body)


def test_adding_a_medicine_that_is_already_on_the_list(client, pid):
    assert add(client, pid, "Zztest").status_code == 200
    r = add(client, pid, "zztest")
    assert r.status_code == 409 and "Edit it" in r.json()["detail"]
    assert add(client, pid, "Zztest", dosage="10mg").json()["medication"]["name"] == "Zztest 10mg"  # another strength


def test_dose_life_cycle(client, pid):
    from backend.services.care_store import get_care_store
    add(client, pid)
    get_care_store().set_medicine(pid, "Zztest", {"effective_from": "2020-01-01T00:00:00+00:00"})
    data = client.get(f"/api/patient/{pid}/doses").json()
    assert data["timezone"] == "Asia/Kolkata" and [d["time"] for d in data["doses"]] == ["00:00", "23:59"]
    dose = data["doses"][0]["id"]
    for status in ("taken", "taken", "skipped"):
        r = client.put(f"/api/patient/{pid}/doses", json={"dose_id": dose, "status": status, "logged_by": "Linda"})
        assert r.status_code == 200 and r.json()["dose"]["status"] == status
    timeline = client.get(f"/api/patient/{pid}/timeline").json()["timeline"]
    assert [i["data"]["type"] for i in timeline] == ["medication_skipped"]
    assert client.put(f"/api/patient/{pid}/doses", json={"dose_id": dose, "status": "waiting"}).status_code == 200
    assert client.get(f"/api/patient/{pid}/timeline").json()["count"] == 0
    assert client.put(f"/api/patient/{pid}/doses", json={"dose_id": "someone else", "status": "taken"}).status_code == 404
    assert client.put(f"/api/patient/{pid}/doses", json={"dose_id": dose, "status": "missed"}).status_code == 422


def test_two_patients_on_one_medicine_keep_their_own_dose(client, pid):
    other = f"TEST-{uuid.uuid4().hex[:8]}"
    client.post("/api/patient", json={"id": other, "name": "Other", "age": 60, "gender": "Other"})
    try:
        add(client, pid, dosage="5mg")
        add(client, other, dosage="10mg")
        assert client.put(f"/api/patient/{other}/medications/Zztest", json={"dosage": "20mg"}).status_code == 200
        assert client.get(f"/api/patient/{pid}/medications").json()["medications"][0]["dosage"] == "5mg"
        assert client.get(f"/api/patient/{other}/medications").json()["medications"][0]["dosage"] == "20mg"
    finally:
        from backend.services.care_store import get_care_store
        get_care_store()._run("MATCH (p:Patient {id: $id}) DETACH DELETE p", id=other)


def test_removing_what_is_not_there_says_so(client, pid):
    assert client.delete(f"/api/patient/{pid}/medications/Zznothing").status_code == 404
    assert client.delete(f"/api/patient/{pid}/conditions/Zznothing").status_code == 404


def test_conditions_can_be_shared_and_keep_their_severity(client, pid):
    for _ in range(2):
        assert client.post(f"/api/patient/{pid}/conditions", json={"name": "Zzcondition", "severity": "severe"}).status_code == 200
    assert client.get(f"/api/patient/{pid}").json()["conditions"][0]["severity"] == "severe"
    assert client.delete(f"/api/patient/{pid}/conditions/Zzcondition").status_code == 200


def test_editing_a_patient_is_saved(client, pid):
    assert client.put(f"/api/patient/{pid}", json={"care_circle": ["Linda", "Asha"]}).status_code == 200
    assert client.get(f"/api/patient/{pid}").json()["care_circle"] == ["Linda", "Asha"]
    assert client.put(f"/api/patient/{pid}", json={"timezone": "Mars/Base"}).status_code == 400


def test_a_range_ending_today_includes_today(client, pid):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    client.post(f"/api/patient/{pid}/symptoms", json={"patient_id": pid, "name": "dizziness", "severity": "mild"})
    today = datetime.now(ZoneInfo("Asia/Kolkata")).date().isoformat()
    assert client.get(f"/api/patient/{pid}/symptoms?start_date={today}&end_date={today}").json()["count"] == 1


def test_a_named_zone_is_returned_as_a_plain_offset(client, pid):
    from backend.services.care_store import get_care_store
    get_care_store()._run("""MATCH (p:Patient {id: $id}) CREATE (p)-[:HAS_EVENT]->(:Event {id: 'x', type: 'note', description: 'hi',
        timestamp: datetime({datetime: localdatetime(), timezone: 'Asia/Kolkata'})})""", id=pid)
    assert client.get(f"/api/patient/{pid}/timeline").json()["timeline"][0]["timestamp"].endswith("+05:30")


def test_schedule_is_checked_and_described(client, pid):
    assert add(client, pid, time_schedule=["8am"]).status_code == 400
    assert add(client, pid, time_schedule=["08:00"], repeat="weekdays", weekdays=[]).status_code == 400
    assert add(client, pid, time_schedule=["08:00"], repeat="weekdays", weekdays=[6]).status_code == 200
    med, = client.get(f"/api/patient/{pid}/medications").json()["medications"]
    assert med["schedule_text"] == "only on Sunday at 08:00"


def test_removing_a_medicine_removes_only_future_doses(client, pid):
    from backend.services.care_store import get_care_store
    add(client, pid)
    get_care_store().set_medicine(pid, "Zztest", {"effective_from": "2020-01-01T00:00:00+00:00"})
    first = client.get(f"/api/patient/{pid}/doses").json()["doses"][0]["id"]
    client.put(f"/api/patient/{pid}/doses", json={"dose_id": first, "status": "taken"})
    client.delete(f"/api/patient/{pid}/medications/Zztest")
    assert [d["status"] for d in client.get(f"/api/patient/{pid}/doses").json()["doses"]] == ["taken"]


def test_search_route_answers_with_or_without_the_list(client):
    r = client.get("/api/medicine-list/search?q=dolo")
    assert r.status_code == 200 and set(r.json()) == {"available", "results"}


def test_usual_times_must_be_times(client, pid):
    assert client.put(f"/api/patient/{pid}", json={"usual_times": ["07:30", "13:00", "20:00", "22:00"]}).status_code == 200
    assert client.put(f"/api/patient/{pid}", json={"usual_times": ["7", "13:00", "20:00", "22:00"]}).status_code == 422


def test_connecting_people(client, pid):
    data = client.get(f"/api/patient/{pid}/contacts").json()
    assert [(p["name"], p["is_patient"], p["state"]) for p in data["people"]] == [("Test Person", True, "none"), ("Linda", False, "none")]
    assert data["reminders_to"] == "Test Person"
    assert client.put(f"/api/patient/{pid}/contacts/reminders", json={"name": "Linda"}).json()["reminders_to"] == "Linda"
    assert client.put(f"/api/patient/{pid}/contacts/reminders", json={"name": "Nobody"}).status_code == 400
    r = client.post(f"/api/patient/{pid}/contacts/link", json={"name": "Linda"})
    assert r.status_code == 409 and "TELEGRAM_BOT_TOKEN" in r.json()["detail"]  # no bot runs in tests
    assert client.post(f"/api/patient/{pid}/contacts/disconnect", json={"name": "Linda"}).status_code == 404


def test_prescriptions_and_questions(client, pid, tmp_path, monkeypatch):
    import json
    from backend.services import trail
    from backend.services.care_store import get_care_store
    monkeypatch.setattr(trail.Trail.__init__, "__defaults__", (tmp_path,))
    get_care_store().prepare()
    add(client, pid, "Zztest", dosage="5mg")
    base = f"/api/patient/{pid}"
    lines = [{"name": "Zztest", "dosage": "10 mg", "timing": "1-0-1", "confirmed": True}, {"name": "Zzother", "confirmed": True}]
    body = {"doctor": "Zz Rao", "date": "2026-12-01", "medicines": lines, "logged_by": "Linda"}
    photo = {"photo": ("a.jpg", b"\xff\xd8\xff000", "image/jpeg")}
    saved = client.post(f"{base}/prescriptions", data={"prescription": json.dumps(body)}, files=photo)
    assert saved.status_code == 200, saved.text
    rx = client.get(f"{base}/prescriptions").json()["prescriptions"][0]
    assert [m["name"] for m in rx["medicines"]] == ["Zztest", "Zzother"] and rx["doctor"] == "Dr. Zz Rao"
    assert client.get(f"{base}/prescriptions/{rx['id']}/photo").content == photo["photo"][1]
    assert client.get(f"/api/patient/other/prescriptions/{rx['id']}/photo").status_code == 404
    assert [m["name"] for m in client.get(f"{base}/medications").json()["medications"]] == ["Zztest"]
    q = client.get(f"{base}/doctor-questions").json()["questions"]
    assert [x["kind"] for x in q] == ["taken_differs"]
    after = client.put(f"{base}/doctor-questions/{q[0]['id']}", json={"state": "answered", "note": "10 is right"}).json()["questions"]
    assert after[0]["state"] == "answered"
    unchecked = {**body, "medicines": [{"name": "Zztest"}]}
    assert client.post(f"{base}/prescriptions", data={"prescription": json.dumps(unchecked)}).status_code == 400
    assert client.post(f"{base}/prescriptions", data={"prescription": json.dumps(body)}, files={"photo": ("a.jpg", b"<html>", "image/jpeg")}).status_code == 400
    assert client.delete(f"{base}/prescriptions/{rx['id']}").status_code == 200
    assert get_care_store()._run("MATCH (d:Doctor {id: $i}) RETURN d.id AS i", i=f"{pid}|zz rao") == []
    assert not list(tmp_path.iterdir())
