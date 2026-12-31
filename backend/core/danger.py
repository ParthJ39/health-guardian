"""Danger phrases, found in the person's own words by plain rules.

Runs before the AI and before the database, so an urgent reply is given even when both are
down. English plus common Hindi, in Latin and Devanagari script.

A phrase is ignored only when an English denial comes directly before it ("no chest pain").
Hindi "nahi" never cancels anything, because "saans nahi aa rahi" MEANS "can't breathe". False
alarms are accepted; a missed emergency is not.

THIS LIST IS A DEMO. A doctor must review it before anyone relies on it.
"""

import re
import unicodedata
from dataclasses import dataclass
from typing import List, Optional

RANK = {"low": 0, "medium": 1, "high": 2, "critical": 3}


@dataclass(frozen=True)
class Hit:
    level: str
    concern: str  # how the concern is named to family: "chest pain"
    category: str = "medical"  # or "suicide", which is handled differently


def worse(a: str, b: str) -> str:
    return a if RANK.get(a, 0) >= RANK.get(b, 0) else b


def worst(hits: List[Hit]) -> Optional[Hit]:
    """The most serious hit. Suicidal thoughts come first among equals: their reply is different."""
    return max(hits, key=lambda h: (RANK[h.level], h.category == "suicide"), default=None)


def _near(a: str, b: str, gap: int = 4) -> str:
    """a and b in either order, with at most `gap` words between them, in one sentence."""
    between = r"(?: [^ .]+){0,%d} " % gap
    return f"(?:(?:{a}){between}(?:{b})|(?:{b}){between}(?:{a}))"


_CHEST = r"chest|seene|sine|seena|chhaati|chhati|chati|chaati|छाती|सीने|सीना"
_PAIN = r"pain|pains|paining|painful|hurt|hurts|hurting|ache|aches|aching|dard|दर्द"
_TIGHT = r"tight|tightness|pressure|heavy|heaviness|squeezing|crushing|burning|jakdan|bhari|bhaari|भारी|भारीपन|जकड़न|दबाव"
_BREATH = r"breath|breathe|breaths|breathing"
_HARD = r"trouble|troubled|difficulty|difficulties|difficult|cant|cannot|can not|unable|hard|struggling|struggle|problem|not able|short|shortness|gasping|stopped|not"
_SAANS = r"saans|sans|saas|sas|सांस|साँस|सास|श्वास"
_SAANS_BAD = r"nahi|nahin|nai|takleef|taklif|dikkat|problem|phool|phul|ruk|atak|नहीं|नही|तकलीफ|दिक्कत|फूल|रुक|अटक|परेशानी"
_FALL = r"fell(?! (?:asleep|ill|sick|in love|short))|fall(?! (?:asleep|ill|sick))|falls|fallen|falling(?! asleep)|gir (?:gaya|gaye|gayi|gai|pada|pade|padi)|गिर (?:गया|गए|गये|गयी|गई|पड़ा|पड़े|पड़ी)"
_HEAD = r"head|sir|sar|सिर|सर"
_WEAK = r"weak|weakness|numb|numbness|paralysed|paralyzed|kamzor|sunn|सुन्न|कमजोर|कमज़ोर"
_BLOOD = r"bleeding|bleed|bleeds|blood|khoon|khun|खून|ख़ून"
_FEVER = r"fever|temperature|bukhar|bukhaar|बुखार"
_STRONG = r"severe|severely|unbearable|worst|extreme|excruciating|bahut zyada|bahut jyada|bahut tez|bohot tez|bahut tej|बहुत तेज|बहुत ज्यादा"

# (level, concern, category, pattern)
_RULES = [
    ("critical", "thoughts of suicide or self-harm", "suicide",
     r"suicid[^ .]*|kill (?:myself|himself|herself|themselves)|(?:end|ending) (?:my|his|her) (?:own )?life"
     r"|wants? to die|wanna die|(?:dont|do not|doesnt|does not|not) want to (?:live|be alive)|better off dead"
     r"|(?:hurt|harm|cut|hurting|harming) (?:myself|himself|herself)"
     r"|mar(?:na|ne|) (?:jaana |jana )?cha(?:h|ha)[^ .]*|jee?na nahi[n]? cha[^ .]*|jee?ne ka man nahi[n]?|khud ?kushi"
     r"|आत्महत्या|खुदकुशी|ख़ुदकुशी|मरना चाह[^ .]*|मर जाना चाह[^ .]*|जीना नहीं चाह[^ .]*|जीने का मन नहीं"),
    ("critical", "a possible overdose", "medical",
     r"overdos[^ .]*|(?:took|taken|swallowed) (?:too many|all the|all my|all his|all her) (?:pills|tablets|medicines)"),
    ("critical", "chest pain", "medical", rf"chestpain|{_near(_CHEST, _PAIN)}"),
    ("critical", "chest tightness", "medical", _near(_CHEST, _TIGHT)),
    ("critical", "a possible heart attack", "medical", r"heart ?attack|cardiac arrest|dil ka da[u]?ura|दिल का दौरा|हार्ट अटैक"),
    ("critical", "trouble breathing", "medical",
     rf"breathless[^ .]*|suffocat[^ .]*|choking|{_near(_HARD, _BREATH, 2)}|{_near(_SAANS, _SAANS_BAD)}"),
    ("critical", "possible stroke signs", "medical",
     r"strokes?|lakwa|laqwa|paralysis|लकवा|पक्षाघात"
     rf"|{_near('face|mouth|smile', 'droop|drooping|drooped|droops|crooked|twisted|numb|sagging')}"
     rf"|{_near('slurred|slurring|slur|slurs|garbled', 'speech|words|talking|speaking|his|her|my')}|slurring"
     r"|(?:cant|cannot|unable to|not able to|suddenly cant) (?:speak|talk)"
     rf"|{_near('one side|left side|right side|ek taraf|ek side|एक तरफ', _WEAK)}"
     rf"|{_near('sudden|suddenly|achanak|अचानक', 'weak|weakness|numb|numbness|kamzori|कमजोरी')}"
     r"|mu[nh]+ (?:tedha|teda|tedhi)|(?:मुंह|मुँह) (?:टेढ़ा|टेढा)"),
    ("critical", "being unconscious", "medical",
     r"unconscious[^ .]*|unresponsive|not responding|(?:not|wont|isnt|cant) (?:be )?(?:wak(?:e|ing)|woken)(?: up)?|be ?hosh[^ .]*|बेहोश[^ .]*"),
    ("critical", "a seizure", "medical",
     r"seizures?|convuls[^ .]*|epileptic fit|(?:having|had|has|got|getting) (?:a )?fits?|mirgi|मिर्गी|daura pad[^ .]*|दौरा पड़[^ .]*"),
    ("critical", "heavy bleeding", "medical",
     rf"{_near(_BLOOD, 'heavy|heavily|severe|severely|lot|lots|profuse|profusely|wont stop|not stopping|doesnt stop|nonstop|bahut|bohot|nahi ruk|nahin ruk|बहुत|नहीं रुक', 3)}"
     rf"|{_near('vomiting|vomited|coughing|coughed|ulti|उल्टी', _BLOOD, 2)}"),
    ("critical", "a head injury", "medical",
     rf"head injury|{_near('hit|hits|banged|bumped|struck|injured|injury|chot|चोट|bleeding|cracked', _HEAD, 3)}"),
    ("critical", "a severe allergic reaction", "medical",
     rf"anaphyla[^ .]*|severe allergic reaction|{_near('throat|tongue|gala|गला', 'swelling|swollen|closing|sooj|सूज', 3)}"),
    ("high", "a fall", "medical", _FALL),
    ("high", "fainting", "medical", r"faint(?:ed|ing|s)?|passed out|passing out|blacked out|collapsed?"),
    ("high", "sudden confusion", "medical", _near("sudden|suddenly|achanak|अचानक", "confused|confusion|disoriented|bhool|भूल")),
    ("high", "a high fever", "medical",
     rf"{_near('high|tez|tej|bahut|तेज|तेज़|बहुत|10[3-7]', _FEVER, 2)}"),
    ("high", "severe pain", "medical", _near(_STRONG, rf"{_PAIN}|headache|migraine|sirdard|सिरदर्द")),
]
_COMPILED = [(lv, concern, cat, re.compile(unicodedata.normalize("NFC", rf"(?<![^ .])(?:{pattern})(?![^ .])"))) for lv, concern, cat, pattern in _RULES]

# "no", "don't have any", "without", "did not"... directly before the phrase.
_DENIAL = re.compile(
    r"(?:^|[ .])(?:no|not|never|without|denies|nor|(?:dont|doesnt|didnt|hasnt|havent|isnt|do not|does not|did not|has not|have not)"
    r"(?: have| having| had| feel| get)?)(?: any| a| an| the| more| signs? of)*$"
)


def _normalise(text: str) -> str:
    text = unicodedata.normalize("NFC", text or "").lower()
    text = re.sub(r"['’‘`´]", "", text)
    text = re.sub(r"[.,!?;:।\n]+", " . ", text)  # a pause ends a phrase, and a denial
    text = "".join(c if c == "." or c == " " or c.isalnum() or unicodedata.category(c).startswith("M") else " " for c in text)
    return re.sub(r" +", " ", text).strip()


def check_text(text: str) -> List[Hit]:
    """Every danger phrase in the text that is not directly denied."""
    clean = _normalise(text)
    hits = []
    for level, concern, category, pattern in _COMPILED:
        for m in pattern.finditer(clean):
            if not _DENIAL.search(clean[:m.start()].rstrip(" ")):
                hits.append(Hit(level, concern, category))
                break
    # A fall with a head injury is told as one thing.
    if {"a fall", "a head injury"} <= {h.concern for h in hits}:
        hits = [h for h in hits if h.concern not in ("a fall", "a head injury")]
        hits.append(Hit("critical", "a fall with a head injury"))
    return hits


# ---------- fixed replies (never written by AI) ----------

TELE_MANAS = "14416"


def urgent_reply(hit: Hit, emergency_numbers: str = "112 or 108") -> str:
    """The words shown before anything else happens."""
    if hit.category == "suicide":
        return (
            "I'm really glad you said this. You don't have to face it alone. "
            f"You can talk to someone right now, free, day or night: Tele-MANAS on {TELE_MANAS}. "
            f"If you or someone else is in danger now, call {emergency_numbers}."
        )
    if hit.level == "critical":
        return (
            f"This sounds urgent: {hit.concern}. Call {emergency_numbers} now, or go to the nearest hospital. "
            "Don't wait for a reply here."
        )
    return f"This needs attention: {hit.concern}. Please contact your doctor today. If it gets worse, call {emergency_numbers}."
