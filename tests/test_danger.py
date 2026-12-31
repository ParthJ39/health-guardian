"""Danger phrases must be caught from the words alone, with no AI and no database."""
import pytest

from backend.agents.tools.alert_checker import AlertChecker
from backend.core.danger import check_text, worst


def level(text):
    hit = worst(check_text(text))
    return hit.level if hit else None


@pytest.mark.parametrize("text", [
    "chest pain", "Pain in my chest since morning", "my chest feels very tight", "chest tightness", "chest is hurting",
    "shortness of breath", "short of breath", "trouble breathing", "breathing trouble", "I can't breathe", "I can’t breathe",
    "she is breathless", "having difficulty in breathing", "not able to breathe",
    "I think he is having a stroke", "his face is drooping", "slurred speech", "her speech is slurred",
    "suddenly weak on one side", "one side of body is numb", "unconscious", "he is not waking up", "she had a seizure",
    "heavy bleeding", "bleeding a lot", "bleeding won't stop", "heart attack",
    "she fell and hit her head", "fell in the bathroom. head is bleeding", "head injury after a fall",
    "suicidal thoughts", "I want to die", "I don't want to live anymore", "he wants to kill himself", "took an overdose",
    # Hindi, Latin script
    "seene mein dard ho raha hai", "saans nahi aa rahi", "saans lene mein takleef", "behosh ho gaye", "papa ko lakwa ho gaya",
    "muh tedha ho gaya", "bahut khoon beh raha hai", "marna chahta hoon", "jeena nahi chahti",
    "gir gaye aur sir par chot lagi",
    # Hindi, Devanagari (phone keyboards type this when dictating)
    "सीने में दर्द हो रहा है", "छाती में दर्द", "सांस नहीं आ रही", "साँस लेने में तकलीफ", "बेहोश हो गए", "लकवा मार गया",
    "मरना चाहता हूँ", "आत्महत्या", "दिल का दौरा",
])
def test_critical(text):
    assert level(text) == "critical"


@pytest.mark.parametrize("text", [
    "Papa fell in the bathroom", "had a fall today", "she fainted", "passed out for a minute", "suddenly confused",
    "high fever", "fever is very high", "severe pain in the knee", "unbearable headache",
    "papa gir gaye", "tez bukhar hai", "bahut tez dard", "गिर गए", "तेज बुखार है",
])
def test_high(text):
    assert level(text) == "high"


@pytest.mark.parametrize("text", [
    "no chest pain", "I don't have chest pain", "she does not have any chest pain", "No trouble breathing today",
    "without chest pain", "he did not fall", "didn't fall", "fell asleep after lunch", "took Metformin", "thoda chakkar aa raha hai",
    "BP 140/90", "mild headache", "slept well", "I am breathing fine", "",
])
def test_not_urgent(text):
    assert level(text) is None


def test_hindi_negation_never_cancels():
    # "nahi" is part of the danger here: "can't breathe"
    assert level("saans nahi aa rahi") == "critical"


def test_denial_only_covers_the_phrase_right_after_it():
    assert level("no fever but chest pain") == "critical"
    assert level("No, chest pain is still there") == "critical"


def test_suicide_is_its_own_category():
    assert worst(check_text("I want to die")).category == "suicide"
    # and it is found even next to another critical concern
    assert "suicide" in {h.category for h in check_text("chest pain, I want to die")}


@pytest.mark.parametrize("symptom,expected", [
    ("shortness of breath", "critical"), ("trouble breathing", "critical"), ("chest tightness", "critical"),
    ("stroke", "critical"), ("fall", "high"), ("suicidal thoughts", "critical"), ("confusion", "high"),
    ("nausea", "medium"), ("tiredness", "low"),
])
def test_triage_of_an_extracted_symptom(symptom, expected):
    assert AlertChecker().execute(symptom=symptom, severity="moderate")["alert_level"] == expected


def test_no_american_emergency_number_anywhere():
    text = AlertChecker().execute(symptom="chest pain")["recommendation"]
    assert "911" not in text and "112" in text and "108" in text
