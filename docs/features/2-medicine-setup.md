# 2. Entering medicines, the first time

**Why.** Everything starts here, and typing it all in is the only real work the family does. So it starts from what is in
the person's hand: the medicine strip. No prescription and no upload is needed.

## How it behaves

1. **Search.** Type a few letters, "dolo 650". The list shows brand, strength and ingredient. **Nothing is chosen
   automatically**, because look-alike names are common. "Not listed? Add it as written" always works.
2. **Check the strength** against the strip. It is filled in from the list but can be changed: the list does not have every strength.
3. **Tap when it is taken:** Morning, Afternoon, Evening, Night. The four times are set once per person, on their About page.
4. **More options**, hidden until needed: some days only, only when needed, last day, food, doctor.
5. **Read it back:** "Dolo 650 mg, every day at 08:00 and 20:00". "Every day" is always spelled out, because reminding
   someone daily about a weekly medicine would be dangerous.

Later on:

- **Another brand from the pharmacist:** Edit, then "Different brand". The history stays together, and reminders show both
  names: "Calpol 650 (paracetamol)".
- **A new time or strength** waits for a yes if someone gets reminders. Until then the old schedule keeps running.

## The logic

**Search** (`backend/services/medicine_list.py`). A local SQLite file with a word index. Every word typed must start a word
in the brand, strength or ingredient. Results are ordered: exact brand, brands starting with it, medicines taken by mouth,
single medicines before combinations, then strength.

**Confirming** (`CareService.change_medicine`, `confirm_medicine`). Each medicine has a `confirm` state:

```mermaid
stateDiagram-v2
  [*] --> pending: added
  pending --> yes: "that's right"
  pending --> disputed: "something's wrong"
  disputed --> pending: family edits it
  yes --> change_pending: new schedule
  change_pending --> yes: "that's right"
  change_pending --> change_disputed: "something's wrong"
  change_disputed --> change_pending: family edits it
```

While a change waits, it sits in `pending` and the confirmed schedule keeps running. A brand, doctor or purpose change
applies at once: it does not change what someone is asked to take.

**What sets the first dose.** Adding or changing a medicine stamps `effective_from`. No dose due before that moment is
created, so a medicine added at 13:00 starts in the evening.

## The medicine list

It is India's [Common Drug Codes](https://www.nrces.in/services/national-releases), about 93,000 brands, © C-DAC / NRCeS,
Pune, under CC BY 4.0. Part of it is SNOMED CT content under the SNOMED CT Affiliate License, and it may be redistributed
within India. So it is **not** in this repository: each person reads the licence and loads it.

```bash
python data/import_medicines.py --help
```

Tried with 45 common Indian names: 41 were found by brand name alone. It holds names only, no interactions.

## What the tests promise

`tests/test_medicine_list.py`, `tests/test_medicine_setup.py`, `tests/test_api.py`

- "dolo650", "DOLO 65" and "650 dolo" all find Dolo 650 mg; odd input is harmless; no list means no search, not an error.
- The old schedule runs until the yes; a disputed change never replaces it.
- A brand swap keeps the morning's dose under the old brand and shows the new one from the next dose.
- The same medicine twice is refused, another strength is accepted.

## Limits

- The list can be missing a strength or a brand.
- "Every second day" and "alternate weeks" cannot be entered yet. Use fixed weekdays.
