"""Finding a medicine by typing a few letters. Uses a handful of invented rows in the official format."""
import pytest

from backend.services.medicine_list import MedicineList, base_ingredients, parse_brand

ROWS = [
    "Dolocold Adult (xylometazoline hydrochloride) 1 mg/1 mL nasal spray", "Dolo (paracetamol) 650 mg oral tablet",
    "Dolo (paracetamol) 500 mg oral tablet", "Pan (pantoprazole sodium) 40 mg gastro-resistant oral tablet",
    "Pan D (domperidone and pantoprazole sodium) 30 mg + 40 mg oral capsule", "Amlong (amlodipine besilate) 5 mg oral tablet",
    "Calpol (paracetamol) 120 mg/5 mL oral suspension", "Covaxin vaccine",
]


@pytest.fixture
def medicines(tmp_path):
    m = MedicineList(tmp_path / "list.db")
    assert m.build((str(i), r) for i, r in enumerate(ROWS)) == 7
    return m


def names(results):
    return [f"{r['brand']} {r['strength']}" for r in results]


def test_exact_brand_first_smallest_strength_first(medicines):
    assert names(medicines.search("dolo")) == ["Dolo 500 mg", "Dolo 650 mg", "Dolocold Adult 1 mg/1 mL"]


@pytest.mark.parametrize("typed", ["dolo 650", "dolo650", "DOLO 65", "650 dolo"])
def test_brand_and_strength_together(medicines, typed):
    assert names(medicines.search(typed)) == ["Dolo 650 mg"]


def test_plain_medicine_before_the_combination(medicines):
    assert names(medicines.search("pan 40")) == ["Pan 40 mg", "Pan D 30 mg + 40 mg"]


def test_ingredient_finds_every_brand(medicines):
    assert {r["brand"] for r in medicines.search("paracetamol")} == {"Dolo", "Calpol"}


@pytest.mark.parametrize("typed", ["", "d", "zzzz", '"', "dolo OR pan", "*", "a' OR 1=1"])
def test_odd_input_is_harmless(medicines, typed):
    assert isinstance(medicines.search(typed), list)


def test_without_the_list_nothing_breaks(tmp_path):
    m = MedicineList(tmp_path / "none.db")
    assert not m.available and m.search("dolo") == []


def test_parts_of_a_name():
    assert parse_brand("Pan D (domperidone and pantoprazole sodium) 30 mg + 40 mg gastro-resistant oral capsule") == {
        "brand": "Pan D", "ingredient": "domperidone and pantoprazole sodium", "strength": "30 mg + 40 mg", "form": "gastro-resistant oral capsule"}


def test_same_ingredient_whatever_the_salt():
    assert base_ingredients("Amlodipine besilate") == base_ingredients("amlodipine") == ["amlodipine"]
    assert base_ingredients("telmisartan and amlodipine besilate") == ["amlodipine", "telmisartan"]
    assert base_ingredients("sodium chloride") == ["sodium chloride"]
