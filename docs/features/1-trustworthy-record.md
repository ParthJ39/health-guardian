# 1. A record you can trust

**Why.** Everything else (reminders, family updates, the doctor report) is only as good as what gets saved. Before this,
a message could vanish, danger words were missed, and "nobody answered" could not be told apart from "not taken".

## How it behaves

- Every scheduled dose has its own record and ends with an honest status ([list](../data-model.md#dose)).
- "Took Metformin" marks a dose only when **exactly one** unanswered dose matches. If two could, it asks.
- "He is taking Metformin" marks nothing. It is a fact about him, not about today.
- An answer can be corrected. The feed shows the new one; the old one stays in the dose's history.
- Blood pressure readings, doctor visits, questions and safety incidents are saved, not only symptoms.
- A medicine that is not on the list becomes a note. It is never added by a chat message.

## The logic

**Danger words** (`backend/core/danger.py`)
1. Lower-case the text and turn punctuation into breaks, so a phrase cannot run across sentences.
2. Look for each rule. Most need two ideas near each other in any order: *chest* + *pain/tight/pressure*.
   English, plus common Hindi in both scripts.
3. Drop a match only if an English denial is directly before it: "no chest pain".
4. The most serious match wins. Suicidal thoughts have their own reply, with Tele-MANAS 14416.

| Level | Examples | Reply |
|---|---|---|
| critical | chest pain, can't breathe, stroke signs, unconscious, seizure, heavy bleeding, fall with head injury | Call 112 or 108 now |
| high | a fall, fainting, sudden confusion, high fever, severe pain | Contact the doctor today |

The AI's reading then goes through the same triage. It can raise the level, never lower it.

**Which dose does a message mean?** (`backend/core/doses.py`) Unanswered doses due in the last 24 hours or the next 90
minutes, whose name, brand or ingredient matches as whole words.

**Making dose records** (`CareService.sync_doses`). Compares the schedule with the records for the last 7 days and today.
It creates what is missing, and removes only future doses nobody has touched. That is why changing a time at noon never
rewrites the morning, and why days when the backend was off show as a gap.

## What the tests promise

| Promise | Test |
|---|---|
| About 60 danger phrases, English and Hindi, are caught, and 14 harmless ones are not | `test_danger.py` |
| With the AI failing, or the database down, "chest pain" still gives the emergency reply, and nothing claims to be saved | `test_pipeline.py` |
| Two possible doses are never guessed | `test_two_possible_doses_are_never_guessed` |
| A double tap makes one entry; a correction replaces it and keeps history | `test_care.py` |
| Yesterday's dose answered today stays yesterday's | `test_care.py` |
| The patient's day is right with the browser in another country | `care.test.mjs` |

## Limits

- The danger list is a demo and needs a doctor's review.
- False alarms are accepted: "no fever or chest pain" still raises one, because the denial is not directly before the phrase.
