"""Search over India's Common Drug Codes, kept in a local file made by data/import_medicines.py.

Optional: without the file, medicines are typed in as written and everything else still works.
"""

import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

LIST_FILE = Path(__file__).resolve().parents[2] / "data" / "medicines.db"

# Salt and water words that do not change which medicine it is: "amlodipine besilate" -> "amlodipine"
_SALTS = {
    "hydrochloride", "hydrobromide", "sodium", "potassium", "calcium", "magnesium", "besilate", "besylate", "maleate", "fumarate",
    "succinate", "tartrate", "phosphate", "sulfate", "sulphate", "bisulfate", "acetate", "citrate", "mesylate", "mesilate", "tosylate",
    "nitrate", "bromide", "chloride", "anhydrous", "monohydrate", "dihydrate", "trihydrate", "hemihydrate", "hydrate", "medoxomil",
    "dihydrochloride", "hydrogen", "disodium", "erbumine", "arginine", "gluconate", "lactate", "pamoate", "propionate", "dipropionate",
}
_NAME = re.compile(r"^(?P<brand>.+?) \((?P<ingredient>.+)\) (?P<rest>[\d.].*)$")
_AMOUNT = r"[\d.,]+(?: (?:million|billion))? ?(?:%|[a-zA-Zµ]+)(?:/[\d.]* ?[a-zA-Z]+)?"
_STRENGTH = re.compile(rf"^(?P<strength>{_AMOUNT}(?: \+ {_AMOUNT})*) ?(?P<form>.*)$")


def base_ingredients(text: str) -> List[str]:
    """What is in it, without salts, sorted: 'Amlodipine besilate and telmisartan' -> ['amlodipine', 'telmisartan']"""
    out = set()
    for part in re.split(r" and | \+ |,|/", (text or "").lower()):
        words = [w for w in re.findall(r"[a-z0-9-]+", part)]
        kept = [w for w in words if w not in _SALTS] or words
        if kept:
            out.add(" ".join(kept))
    return sorted(out)


def parse_brand(name: str) -> Optional[Dict[str, str]]:
    """'Dolo (paracetamol) 650 mg oral tablet' -> its parts. None when it does not follow the pattern."""
    m = _NAME.match(name.strip())
    if not m:
        return None
    s = _STRENGTH.match(m["rest"])
    return {"brand": m["brand"], "ingredient": m["ingredient"], "strength": s["strength"] if s else "", "form": s["form"] if s else m["rest"]}


class MedicineList:
    def __init__(self, path: Path = LIST_FILE):
        self.path = Path(path)

    @property
    def available(self) -> bool:
        return self.path.exists()

    def build(self, brand_names) -> int:
        """Write a new list from (code, full name) pairs, then swap it in."""
        fresh = self.path.with_suffix(".new")
        fresh.unlink(missing_ok=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(fresh)
        db.executescript("""
            CREATE TABLE medicine (id INTEGER PRIMARY KEY, code TEXT, brand TEXT, ingredient TEXT, strength TEXT, form TEXT);
            CREATE VIRTUAL TABLE words USING fts5(text, content='', prefix='2 3 4');
        """)
        n = 0
        for code, name in brand_names:
            p = parse_brand(name)
            if not p:
                continue
            n += 1
            db.execute("INSERT INTO medicine VALUES (?,?,?,?,?,?)", (n, code, p["brand"], p["ingredient"], p["strength"], p["form"]))
            db.execute("INSERT INTO words(rowid, text) VALUES (?,?)", (n, f"{p['brand']} {p['strength']} {p['ingredient']}"))
        db.commit()
        db.close()
        fresh.replace(self.path)
        return n

    def search(self, text: str, limit: int = 12) -> List[Dict[str, str]]:
        """Every word typed must start a word in the brand, strength or ingredient. Brands that start with the text come first."""
        words = re.findall(r"[^\W_]+", (text or "").lower())
        words = [w for x in words for w in re.findall(r"\d+|[^\d]+", x)]  # "dolo650" -> dolo 650
        if not self.available or len("".join(words)) < 2:
            return []
        typed = " ".join(words)
        db = sqlite3.connect(f"file:{self.path}?mode=ro", uri=True)
        try:
            rows = db.execute("""
                SELECT code, brand, ingredient, strength, form FROM words JOIN medicine ON medicine.id = words.rowid
                WHERE words MATCH ? LIMIT 3000
            """, (" ".join(f'"{w}"*' for w in words),)).fetchall()
        finally:
            db.close()

        def rank(r):
            brand = r[1].lower()
            first = brand.split()[0] if brand.split() else brand
            by_mouth = "oral" in r[4]
            return (
                brand != typed and first != words[0],  # the exact name
                not brand.startswith(words[0]),
                not by_mouth,
                r[2].count(" and "),  # plain medicines before combinations
                len(brand), brand, _number(r[3]),
            )
        rows.sort(key=rank)
        return [dict(zip(("code", "brand", "ingredient", "strength", "form"), r)) for r in rows[:limit]]


def _number(strength: str) -> float:
    """In mg where it can be, so 1 g sorts after 650 mg."""
    m = re.match(r"([\d.]+) ?(\w*)", strength or "")
    try:
        return float(m[1]) * {"g": 1000, "mcg": 0.001}.get(m[2], 1) if m else 0
    except ValueError:
        return 0


def get_medicine_list() -> MedicineList:
    return MedicineList()
