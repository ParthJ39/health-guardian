# How it works

## The whole system

```mermaid
flowchart LR
  subgraph People
    P[Parent or helper]
    F[Family]
  end
  W[Web app<br/>web/] -->|REST and WebSocket| B
  subgraph B[One backend program · backend/]
    API[API routes<br/>backend/api, main.py]
    AG[Message pipeline<br/>backend/agents]
    CARE[Care service<br/>backend/services/care.py]
    CORE[Plain rules<br/>backend/core]
  end
  F --> W
  P --> W
  API --> AG
  API --> CARE
  AG --> CARE
  AG --> CORE
  CARE --> CORE
  CARE --> N[(Neo4j)]
  AG -->|only to read words<br/>and phrase replies| O[OpenAI]
```

## Who does what

| Part | Job | Rule |
|---|---|---|
| `backend/core/` | Danger words, when doses are due, which dose a message means | Plain functions. No database, network or AI, so every rule can be tested alone |
| `backend/services/care.py` | **The only way to change a dose or log an entry** | Everything else calls it, so no two parts can disagree |
| `backend/services/care_store.py` | Neo4j reads and writes | Small set of general operations, with an in-memory twin for tests |
| `backend/services/neo4j_service.py` | Patients, medicines, conditions, timeline | |
| `backend/agents/guardian_agent.py` | One path for every message | Never raises; its status says what happened |
| `backend/services/llm_service.py` | All OpenAI calls | Nothing clinical is decided here |
| `backend/bot/` | Telegram reminders. **In development**, and off by default | Only `channel.py` knows about Telegram |
| `backend/services/trail.py`, `backend/core/trail.py` | Prescriptions and the questions for the doctor | Shows differences, never says who is right |
| `web/src/lib/care.ts` | What the Today screen shows and flags | Every flag can be explained in one sentence |

## What happens to a message

```mermaid
flowchart TD
  A[Someone writes a message] --> B{Danger words?<br/>plain rules}
  B -->|yes| C[Emergency numbers, at once]
  B --> D[Keep the message exactly as written]
  C --> D
  D -->|database down| X[Say plainly: not saved]
  D --> E[AI reads it into symptoms, medicines, events]
  E -->|AI fails| Y[Keep it, mark it 'not read', tell the person]
  E --> G[Triage rules. Can raise the level, never lower it]
  G --> H[Save each entry, linked to the message]
  H --> I[Reply]
```

A message marks a dose only when all of this is clear:

- **Which dose.** If more than one could match, it asks.
- **Which day.** "Yesterday" is matched with yesterday's doses. A message that is read late counts for the time it was written.
- **Whose.** "Mummy took hers" never marks Papa's dose. Two people of the same gender can't be told apart this way.

A dose and its line in the history are saved together, or not at all.

Questions for the doctor take a different path, with no AI: plain rules in `backend/core/trail.py` compare the saved
prescriptions with what is really taken.

## Time

Everything is on **the patient's clock**, because the person reading may live abroad.

- Each patient has a time zone (`Asia/Kolkata` unless set otherwise).
- Entries are saved with their real offset: `2026-12-31T08:00:00+05:30`.
- Times the scheduler compares are kept as UTC text, which sorts in time order.
- The web app turns every moment into the patient's time before showing it (`web/src/lib/time.ts`).

## When something breaks

| What breaks | What people see |
|---|---|
| OpenAI | The message is kept and marked "not read". Danger words still work. |
| Reading a prescription photo | They are asked to type it in. Nothing is saved from a failed read. |
| Neo4j | "Your message was not saved." Danger words still work. |
| The backend | The web app says it cannot reach it, and keeps the typed text. |
