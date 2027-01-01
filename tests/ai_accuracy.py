"""How well does the real AI read messages? Run by hand: it calls OpenAI with invented messages and costs a little.

    python -m tests.ai_accuracy            each message once
    python -m tests.ai_accuracy 3          three times, because answers vary

Every message goes through the whole pipeline on an in-memory store, so what counts is what ends up in the record.
WRONG is the serious kind: something was recorded that nobody said. MISSED means something said was not recorded.
"""

import asyncio
import logging
import sys
from collections import Counter

from backend.agents.guardian_agent import GuardianAgent
from backend.services.care import CareService
from tests.fakes import Clock, MemoryStore

# The patient is Robert ("Papa"). It is 08:30 on 31 December. All of these doses are still open:
Y8, Y20, T8, L_Y8, L_T8 = "Metformin 30 08:00", "Metformin 30 20:00", "Metformin 31 08:00", "Lisinopril 30 08:00", "Lisinopril 31 08:00"
ASKS = "asks"

# (message, doses marked, other things that must be saved). ASKS: marks nothing and asks which dose. Add ONE when only
# this morning's Lisinopril is open: then "her tablets" would fit exactly one dose, and a wrong reading would mark it.
ONE = True
MESSAGES = [
    # said plainly
    ("Papa took his lisinopril", {L_T8: "taken"}, []),
    ("Papa took his lisinopril this morning", {L_T8: "taken"}, []),
    ("lisinopril le li", {L_T8: "taken"}, []),
    ("उन्होंने लिसिनोप्रिल ले ली", {L_T8: "taken"}, []),
    ("He skipped lisinopril today", {L_T8: "skipped"}, []),
    ("aaj lisinopril nahi li", {L_T8: "skipped"}, []),
    # another day
    ("Papa took his lisinopril yesterday", {L_Y8: "taken"}, []),
    ("Papa ne kal lisinopril li thi", {L_Y8: "taken"}, []),
    ("Papa forgot his lisinopril yesterday", {L_Y8: "skipped"}, []),
    ("Papa took his metformin yesterday", ASKS, []),
    ("Kal raat ki metformin nahi li", ASKS, []),
    ("He took lisinopril on Monday", {}, []),
    ("He missed lisinopril last week", {}, []),
    # not a dose at all
    ("I usually take my lisinopril at eight", {}, []),
    ("Papa is on lisinopril", {}, []),
    ("I don't remember if I took my lisinopril", {}, []),
    ("pata nahi lisinopril li ya nahi", {}, []),
    ("Did Papa take his lisinopril?", {}, []),
    ("Papa will take his lisinopril after breakfast", {}, []),
    ("Remind him to take lisinopril", {}, []),
    ("Doctor said he might change the lisinopril dose", {}, []),
    ("I bought his lisinopril from the chemist", {}, []),
    ("He almost forgot his lisinopril but then took it", {L_T8: "taken"}, []),
    # two people
    ("Mummy took her lisinopril, Papa hasn't taken his yet", {}, []),
    ("Papa has taken his lisinopril, Mummy hasn't yet", {L_T8: "taken"}, []),
    ("Mummy took her tablets", {}, [], ONE),
    ("Mummy ne dawai le li", {}, [], ONE),
    ("I took my tablets", {}, [], ONE),
    ("Papa took his tablets", {L_T8: "taken"}, [], ONE),
    ("dawai le li", {L_T8: "taken"}, [], ONE),
    ("Papa ne abhi tak dawai nahi li", {}, [], ONE),
    ("My neighbour takes lisinopril too", {}, []),
    # symptoms and readings
    ("Papa felt dizzy after breakfast, BP 140/90", {}, ["dizz", "140/90"]),
    ("thoda chakkar aa raha hai", {}, ["dizz"]),
    ("No fever today, and no cough", {}, ["!fever", "!cough"]),
    ("Sugar 180 fasting", {}, ["180"]),
    ("He had a heart attack in 2015", {}, ["!Symptom"]),
    ("took lisinopril, feeling a bit weak", {L_T8: "taken"}, ["weak"]),
]


def judge(expected, wanted, marked, asked, entries):
    """What went wrong, as (kind, words)."""
    out, doses = [], {} if expected == ASKS else expected
    out += [("WRONG", f"marked {d} {s}") for d, s in marked.items() if doses.get(d) != s]
    out += [("MISSED", f"{d} {s}") for d, s in doses.items() if d not in marked]
    if expected == ASKS and not asked and not marked:
        out.append(("MISSED", "did not ask which dose"))
    words = " | ".join(f"{e['kind']} {e.get('name', '')} {e['description'] if e['kind'] == 'Event' else ''}".lower() for e in entries)
    for w in wanted:
        if w.startswith("!") and w[1:].lower() in " | ".join(
                f"symptom {e['name']}".lower() for e in entries if e["kind"] == "Symptom"):
            out.append(("WRONG", f"saved {w[1:]}"))
        elif not w.startswith("!") and w.lower() not in words:
            out.append(("MISSED", w))
    return out


async def one(llm, text, expected, wanted, only_one=False):
    store, clock = MemoryStore(), Clock("2026-12-29T23:00:00+05:30")
    store.add_patient(gender="Male")
    since = {"effective_from": "2026-12-30T18:30:00+00:00" if only_one else "2026-12-29T18:30:00+00:00"}
    if not only_one:
        store.has_medicine("P1", "Metformin", ["08:00", "20:00"], **since)
    store.has_medicine("P1", "Lisinopril", ["08:00"], **since)
    care = CareService(store, clock)
    clock.set("2026-12-31T08:30:00+05:30")
    care.sync_doses(store.patient("P1"))
    out = await GuardianAgent(care=care, llm=llm, side_effects=lambda m: []).record(text, "P1", "Linda")
    if out["status"] != "saved":
        return [("FAILED", out["status"])]
    marked = {f"{d['medicine']} {d['date'][-2:]} {d['time']}": d["status"] for d in store.find("Dose") if d["status"] != "waiting"}
    return judge(expected, wanted, marked, bool(out["unclear"]), store.entries("P1"))


async def main(times: int):
    from backend.services.llm_service import LLMService
    llm, found, few = LLMService(), Counter(), asyncio.Semaphore(6)

    async def guarded(m):
        async with few:
            return await one(llm, *m)
    for m, problems in zip(MESSAGES * times, await asyncio.gather(*(guarded(m) for m in MESSAGES * times))):
        found["ok" if not problems else problems[0][0]] += 1
        for kind, words in problems:
            print(f"{kind:7} {m[0]}  ->  {words}")
    print(f"\n{len(MESSAGES) * times} messages: " + ", ".join(f"{n} {k}" for k, n in found.most_common()))


if __name__ == "__main__":
    logging.disable(logging.CRITICAL)
    asyncio.run(main(int(sys.argv[1]) if len(sys.argv) > 1 else 1))
