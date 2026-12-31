"""Seven invented days on the clock, with the things real life does to a schedule."""
import pytest

from tests.bot_world import ready


def day(n):
    return "2026-12-31" if n == 0 else f"2027-01-0{n}"


def test_seven_days():
    w, robert = ready(times=("08:00", "20:00"))
    linda = w.connect("Linda", "L")
    linda.tap("tell me when")

    def at(n, hhmm, step=5):
        w.run_until(f"{day(n)}T{hhmm}:00+05:30", step)

    def reminder():
        return next(i for i in range(1, 15) if any(b in ("Taken all", "Taken") for b in robert.buttons(i)))

    # 1: everything on time
    at(0, "08:05"); robert.tap("Taken all"); at(0, "20:05"); robert.tap("Taken all")  # noqa: E702
    # 2: forgets the morning, answers four hours late; takes one of two in the evening
    at(1, "12:00"); robert.tap("Taken all", reminder()); at(1, "20:05")  # noqa: E702
    robert.tap("Some of them"); robert.tap("Amlodipine"); robert.tap("Done"); robert.tap("Skipped")  # noqa: E702
    # 3: taps the wrong thing and corrects it; Linda records the evening first
    at(2, "08:05"); robert.tap("Skipping"); robert.tap("Change"); robert.tap("Metformin"); robert.tap("Taken")  # noqa: E702
    at(2, "19:55")
    for d in w.care.doses_between(w.patient, day(2), day(2)):
        if d["time"] == "20:00":
            w.care.set_status(d["id"], "taken", "Linda")
    # 4: the backend is off from the evening until the next day at noon
    at(3, "08:05"); robert.tap("Taken all"); w.start(); w.clock.set(f"{day(4)}T12:00:00+05:30"); w.bot.tick()  # noqa: E702
    # 5: the evening time moves to 21:00; Robert agrees
    w.care.change_medicine(w.patient, "Metformin", {"time_schedule": ["08:00", "21:00"]}, "Linda")
    at(4, "12:10"); robert.tap("Yes, that's right")  # noqa: E702
    at(4, "20:05"); robert.tap("Taken"); at(4, "21:05"); robert.tap("Taken")  # noqa: E702
    # 6: ignores the bot all day. 7: back to normal
    at(6, "08:05"); robert.tap("Taken all"); at(6, "22:00")  # noqa: E702

    got = {n: [(d["time"], d["medicine"][:3], d["status"]) for d in w.care.doses_between(w.patient, day(n), day(n))] for n in range(7)}
    T, S, NR, NA = "taken", "skipped", "no_reply", "not_asked"
    assert [s for *_, s in got[0]] == [T, T, T, T]
    assert got[1] == [("08:00", "Aml", T), ("08:00", "Met", T), ("20:00", "Aml", T), ("20:00", "Met", S)]
    assert got[2] == [("08:00", "Aml", S), ("08:00", "Met", T), ("20:00", "Aml", T), ("20:00", "Met", T)]
    assert [s for *_, s in got[3]] == [T, T, NA, NA]
    assert got[4] == [("08:00", "Aml", NA), ("08:00", "Met", NA), ("20:00", "Aml", T), ("21:00", "Met", T)]
    assert [s for *_, s in got[5]] == [NR] * 4
    assert [s for *_, s in got[6]][:2] == [T, T]
    # Nobody was ever told a dose was missed, and the family heard one summary for each day the backend was on.
    everything = " ".join(robert.texts + linda.texts)
    assert "missed" not in everything.replace("doesn't mean they were missed", "")
    assert sum("Robert's day" in t for t in linda.texts) == 6
    # One feed line per dose, whatever happened to it.
    dose_lines = [e["dose_id"] for e in w.store.entries("P1") if e.get("dose_id")]
    assert len(dose_lines) == len(set(dose_lines))


@pytest.mark.neo4j
def test_a_day_on_the_real_database():
    """The same code against Neo4j, with a throwaway patient."""
    import uuid

    from tests.bot_world import Phone, World
    from tests.fakes import Clock
    from tests.test_care import neo4j_store
    pid = f"TEST-{uuid.uuid4().hex[:8]}"
    store = neo4j_store(pid)
    store.patients = lambda: [store.patient(pid)]  # leave every other patient alone
    try:
        store.set_medicine(pid, f"Testmed {pid}", {"confirm": "yes", "effective_from": "2026-12-30T00:00:00+00:00"})
        w = World(store=store, clock=Clock(), pid=pid)
        phone = w.connect("Test Person", f"chat-{pid}")
        linda = w.connect("Linda", f"linda-{pid}")
        linda.tap("tell me when")
        w.tick()
        phone.tap("Yes, that's right")
        w.tick("08:00")
        phone.tap("Taken")
        assert w.status("08:00") == "taken"
        w.llm.entities["symptoms"] = [{"name": "dizziness", "severity": "mild"}]
        phone.say("dizzy", id=f"9-{pid}")
        assert "Saved: dizziness" in phone.last
        phone.say("chest pain", id=f"10-{pid}")
        assert "chest pain" in linda.last
        w.run_until("21:35", step=5)
        assert w.status("20:00") == "no_reply" and "Robert" not in linda.last and "Test's day" in linda.last
        assert any("No reply yet" in t for t in linda.texts)
        w.start()
        n = len(phone.messages)
        w.tick(minutes=1)
        assert len(phone.messages) == n
        assert Phone(w, "x").messages == []
    finally:
        store._run("MATCH (p:Patient {id: $id}) OPTIONAL MATCH (p)-[]->(n) WHERE NOT n:Medication DETACH DELETE n, p", id=pid)
        store._run("MATCH (m:Medication {name: $n}) DETACH DELETE m", n=f"Testmed {pid}")
