# 6. The medicine trail

**Why.** Each doctor sees their own prescription. Nobody sees all of them beside what is really taken. The app connects them
and turns differences into questions for the next visit.

## What it looks like

On the **Doctor** page, and as the first page of the PDF report:

```
Metformin: two prescriptions give different doses. Which dose is current?
  | Dr. Mehta, 10 Nov 2026: Metformin 1 g, 0-0-1
  | Dr. Rao, 1 Dec 2026: Glycomet 500 mg, 1-0-1
  | Taking: Glycomet (metformin) 500 mg, every day at 08:00 and 20:00
  [ Answered ] [ Hide ]
```

The lines below a question are the facts behind it, so anyone can check it against the paper.

## Adding a prescription

1. Take a photo, or type it in.
2. The AI makes a **draft** of every medicine it can see.
3. A person checks each line beside the photo and taps "This matches the paper". There is no "confirm all", and saving is not
   possible until every line is checked. The backend refuses unchecked lines too.
4. Saving **never changes what the person takes**. New medicines can then be added one at a time.

**Why so strict?** In a trial with an invented prescription, one line was blurred on purpose. The AI filled it in and did *not*
mark it as unclear. It was right that time, but nobody could have known. So the screen treats every line as unchecked.

## The checks

Plain rules in `backend/core/trail.py`. A doctor's *current* prescription is their newest one.

| When | What the family sees |
|---|---|
| Two doctors' current prescriptions list it | Listed by Dr. A and Dr. B. Are both meant? |
| They give different doses | Two prescriptions give different doses. Which dose is current? |
| The dose taken differs from the newest prescription for it | The dose being taken differs from the prescription |
| It was on a doctor's earlier prescription, is missing from the newer one, and is still taken | Not on Dr. Mehta's latest prescription. Is it still needed? |
| Taken, but on no saved prescription | No prescription saved for this |
| Two medicines taken contain the same ingredient | Dolo and Sumo both contain paracetamol. Are both meant? |
| A reported symptom is a listed side effect of two or more medicines | Dizziness is listed for 4 of these medicines, from 3 doctors |
| Someone wrote a question, in the bot or the app | Their question |

- **Same medicine** means the same name, or the same ingredients without salts: "Glycomet" and "Metformin".
- **Different dose** is raised only when both amounts are clear. "0.5 g" equals "500 mg"; "1 tablet" is never compared.
- **A doctor not mentioning another doctor's medicine raises nothing.** That is normal.
- **Hidden or answered questions stay away until the facts behind them change.** A question's id is made from those facts.
- With nothing to ask it says "Nothing to ask about in what's been saved here", **never "all clear"**.

## In the graph

```mermaid
flowchart LR
  D((Doctor)) -->|WROTE| R((Prescription)) -->|"LISTS<br/>dose and timing as written"| M((Medication))
  P((Patient)) -->|HAS_PRESCRIPTION| R
  P -->|"TAKES<br/>what is really taken"| M
  M -->|CAUSES| S((SideEffect))
```

See it in Neo4j Desktop's Query tool:

```cypher
MATCH path = (:Doctor)-[:WROTE]->(:Prescription)-[:LISTS]->(:Medication) RETURN path
```

## Photos

Kept in `data/uploads/` on this computer, never in git, and only if the prescription is saved. The photo is sent to OpenAI to
be read. Removing a prescription deletes its photo.

## What the tests promise

`tests/test_trail.py`, and one route test in `tests/test_api.py`

- Every check has a test for when it appears and when it must not.
- An unchecked line, a future date, a missing doctor, or a file that is not a photo saves nothing.
- Saving a prescription leaves the medicine list exactly as it was.
- No question contains words like "mistake", "wrong" or "should".

## Limits

- The checks know only what has been saved. They are not an interaction checker.
- Side effects come from a small demo list.
- Handwritten prescriptions have not been tried.
- The strip is compared by eye; the app does not read a photo of it.
