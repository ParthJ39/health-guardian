"""The questions for the doctor: when each appears, and when it must not."""
import pytest

from backend.core import trail
from backend.services.care import CareService
from backend.services.trail import Trail
from tests.fakes import Clock, MemoryStore


def med(name, dosage="", **more):
    return {"name": name, "dosage": dosage, "time_schedule": ["08:00"], **more}


def rx(doctor, date, *medicines):
    return {"doctor": doctor, "date": date, "at": date, "medicines": list(medicines)}


def ask(taken=(), prescriptions=(), symptoms=(), effects=None, asked=()):
    found = trail.questions(list(taken), list(prescriptions), [{"name": s} for s in symptoms], lambda m: (effects or {}).get(m, []), list(asked))
    return {q["kind"]: q for q in found}


METFORMIN = med("Metformin", "500 mg")


def test_two_doctors_list_it():
    q = ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", METFORMIN), rx("Dr. Mehta", "2026-11-01", med("Glycomet", "500mg", ingredient="metformin hydrochloride"))])
    assert set(q) == {"two_doctors"} and "Dr. Mehta and Dr. Rao" in q["two_doctors"]["title"]
    assert q["two_doctors"]["chain"] == ["Dr. Mehta, 1 Nov 2026: Glycomet 500mg", "Dr. Rao, 1 Dec 2026: Metformin 500 mg",
                                         "Taking: Metformin 500 mg, every day at 08:00"]


def test_one_doctor_writing_it_twice_is_normal():
    assert not ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", METFORMIN), rx("dr rao", "2026-11-01", METFORMIN)])


def test_two_prescriptions_with_different_doses_is_one_question():
    q = ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", med("Metformin", "1 g")), rx("Dr. Mehta", "2026-11-01", METFORMIN)])
    assert set(q) == {"doses_differ"}


def test_same_amount_written_differently_is_not_a_difference():
    assert not ask([med("Metformin", "0.5g")], [rx("Dr. Rao", "2026-12-01", med("Metformin", "500 MG"))])


@pytest.mark.parametrize("written", ["", "1 tablet", "500", "two 250 mg"])
def test_an_unclear_dose_raises_nothing(written):
    assert not ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", med("Metformin", written))])


def test_taking_a_different_dose_from_the_latest_prescription():
    assert set(ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", med("Metformin", "850 mg")), rx("Dr. Rao", "2026-10-01", METFORMIN)])) == {"taken_differs"}


def test_left_off_the_same_doctors_newer_prescription():
    old, new = rx("Dr. Mehta", "2026-10-01", METFORMIN, med("Aspirin", "75 mg")), rx("Dr. Mehta", "2026-12-01", METFORMIN)
    q = ask([METFORMIN, med("Aspirin", "75 mg")], [old, new])
    assert set(q) == {"dropped"} and "Aspirin: not on Dr. Mehta's latest" in q["dropped"]["title"]
    assert not ask([METFORMIN], [old, new])  # no longer taken: nothing to ask


def test_another_doctor_not_mentioning_it_is_normal():
    assert not ask([METFORMIN, med("Aspirin", "75 mg")], [rx("Dr. Rao", "2026-10-01", METFORMIN), rx("Dr. Mehta", "2026-12-01", med("Aspirin", "75 mg"))])


def test_no_prescription_only_once_some_are_saved():
    assert not ask([METFORMIN])
    assert set(ask([METFORMIN, med("Aspirin")], [rx("Dr. Rao", "2026-12-01", METFORMIN)])) == {"no_prescription"}


def test_a_symptom_listed_for_several_medicines():
    effects = {"Lisinopril": ["Dizziness"], "Amlodipine": ["Dizziness", "Swelling"], "Metformin": ["Nausea"]}
    taken = [med("Lisinopril", prescribing_doctor="Dr. Rao"), med("Amlodipine", prescribing_doctor="Mehta"), METFORMIN]
    q = ask(taken, symptoms=["dizziness", "Dizziness", "nausea"], effects=effects)
    assert set(q) == {"symptom"} and "2 of these medicines, from 2 doctors" in q["symptom"]["title"] and "Reported 2 times" in q["symptom"]["chain"][0]


def test_the_same_ingredient_in_two_brands():
    q = ask([med("Dolo", ingredient="paracetamol"), med("Sumo", ingredient="nimesulide and paracetamol")])
    assert "both contain paracetamol" in q["same_ingredient"]["title"]
    assert not ask([med("Dolo", ingredient="paracetamol"), med("Ecosprin", ingredient="aspirin")])


def test_wording_never_blames_or_advises():
    everything = [
        ask([METFORMIN, med("Dolo", "650 mg", ingredient="paracetamol"), med("Calpol", "650 mg", ingredient="paracetamol")],
            [rx("Dr. Rao", "2026-12-01", med("Metformin", "1 g")), rx("Dr. Mehta", "2026-11-01", METFORMIN)]),
        ask([METFORMIN], [rx("Dr. Rao", "2026-12-01", med("Metformin", "850 mg"))])]
    words = str(everything).lower() + trail.NOTHING_FOUND.lower()
    for bad in ("mistake", "wrong", "error", "should", "stop taking", "all clear", "safe"):
        assert bad not in words


# ---------- saving ----------

@pytest.fixture
def world(tmp_path):
    store = MemoryStore()
    p = store.add_patient()
    store.has_medicine(name="Metformin")
    care = CareService(store, Clock())
    return Trail(care, lambda m: [], tmp_path / "photos"), store, p


GOOD = {"doctor": "Rao", "date": "2026-12-01", "medicines": [{"name": "Metformin", "dosage": "850 mg", "confirmed": True}]}
JPEG = b"\xff\xd8\xff" + b"0" * 20


def test_saving_changes_nothing_that_is_taken(world):
    t, store, p = world
    before = store.medicines("P1")
    saved = t.save(p, {**GOOD, "medicines": GOOD["medicines"] + [{"name": "Aspirin", "confirmed": True}]}, "Linda", JPEG)
    assert store.medicines("P1") == before and saved["doctor"] == "Dr. Rao" and saved["confirmed_by"] == "Linda"
    assert t.photo(saved).read_bytes() == JPEG
    assert t.remove("P1", saved["id"]) and not list(t.photos.iterdir()) and not store.prescriptions("P1")


@pytest.mark.parametrize("change,words", [
    ({"medicines": [{"name": "Metformin"}]}, "confirm each"), ({"medicines": []}, "at least one"), ({"doctor": "Dr."}, "doctor"),
    ({"date": ""}, "date"), ({"date": "2027-05-01"}, "future")])
def test_what_is_refused(world, change, words):
    t, store, p = world
    with pytest.raises(ValueError, match=words):
        t.save(p, {**GOOD, **change}, "Linda", JPEG)
    assert not store.prescriptions("P1") and not t.photos.exists()


def test_a_file_that_is_not_a_photo(world):
    t, store, p = world
    with pytest.raises(ValueError):
        t.save(p, GOOD, "Linda", b"<svg onload=alert(1)>")


def test_hidden_until_the_facts_change(world):
    t, store, p = world
    t.save(p, GOOD, "Linda")
    q = t.questions(p)["questions"][0]
    t.set_question(p, q["id"], "answered", "850 is right", "Linda")
    q2 = t.questions(p)["questions"][0]
    assert (q2["state"], q2["note"]) == ("answered", "850 is right")
    store.set_medicine("P1", "Metformin", {"dosage": "1 g"})
    assert t.questions(p)["questions"][0]["state"] == "open"


def test_questions_people_wrote_and_what_was_reported(world):
    t, store, p = world
    t.care.log_event(p, "question", "Can I take a painkiller?", "Robert Johnson")
    t.care.log_symptom(p, {"name": "cough"}, "cough")
    t.care.now.forward(days=1)
    t.care.log_event(p, "doctor_visit", "Saw Dr. Rao")
    t.care.now.forward(days=1)
    t.care.log_symptom(p, {"name": "dizziness"}, "dizzy")
    data = t.questions(p)
    assert data["questions"][0]["title"] == "Can I take a painkiller?" and data["reported"] == [{"name": "dizziness", "times": 1}]


def test_the_pdf_opens_with_the_questions(world):
    from backend.utils.pdf_generator import HealthReportGenerator
    t, store, p = world
    t.save(p, {**GOOD, "doctor": "Rao <b> & Sons"}, "Linda")
    pdf = HealthReportGenerator().generate_report(p, [], [], [], "2026-12-01", "2026-12-31", t.questions(p))
    assert pdf[:4] == b"%PDF" and len(pdf) > 2000
