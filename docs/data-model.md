# What is stored

Neo4j, a graph database. Browse it from the Query tool in Neo4j Desktop.

```mermaid
flowchart LR
  P((Patient)) -->|TAKES<br/>dose, times, brand, doctor| M((Medication))
  P -->|HAS_DOSE| D((Dose))
  D -->|OF| M
  P -->|HAS_MESSAGE| MSG((Message))
  P -->|EXPERIENCED| S((Symptom))
  P -->|HAS_EVENT| E((Event))
  S -->|FROM| MSG
  E -->|FROM| MSG
  P -->|REACHED_BY| CT((Contact))
  P -->|HAS_PROMPT| PR((Prompt))
  P -->|HAS_NOTICE| OB((Outbox))
  P -->|HAS_PRESCRIPTION| RX((Prescription))
  DR((Doctor)) -->|WROTE| RX
  RX -->|LISTS<br/>dose as written| M
  P -->|HAS_QUESTION| Q((Question))
  P -->|HAS_CONDITION| C((Condition))
  M -->|CAUSES| SE((SideEffect))
  M -->|INTERACTS_WITH| M
```

**Shared or personal?** `Medication`, `Condition` and `SideEffect` are shared by all patients. Everything about how one
person takes a medicine sits on their own `TAKES` link, so two people on the same medicine never share a dose.

## How someone takes a medicine (`TAKES`)

`dosage`, `time_schedule`, `repeat`, `weekdays`, `end_date`, `food`, `brand`, `ingredient`, `prescribing_doctor`, plus:

- `confirm`: whether the person has checked it. `pending` (waiting for a yes), `yes`, `disputed` (they said it is wrong), and
  `change_pending` or `change_disputed` for a new schedule.
- `pending`: the new schedule while it waits. The confirmed one keeps running until the yes.
- `effective_from`: the moment the current schedule began.

## Dose

One record per scheduled dose. Its id is `patient|medicine|date|time`, so it cannot exist twice.

| Field | Meaning |
|---|---|
| `date`, `time` | On the patient's calendar and clock |
| `due` | The same moment as UTC text |
| `status` | See below |
| `by`, `answered_at`, `channel` | Who said so, when, and from where |
| `history` | Earlier answers, and who changed them |
| `asks`, `laters`, `next_at` | Used by reminders |

| Status | Meaning |
|---|---|
| `waiting` | Nobody has answered yet |
| `taken` | Someone confirmed it |
| `skipped` | Someone said it was not taken |
| `not_sure` | The person was asked and does not remember |
| `no_reply` | Asked twice, nobody answered. **Not the same as missed** |
| `not_asked` | No reminder reached anyone |

## Message

Exactly what someone wrote, kept before anyone tries to understand it. `state` is `saved`, `read`, `unread`,
`unreadable`, `private` or `corrected`. Entries made from it carry its id, so "That's wrong" can remove them and keep the words.

## Bot records

For the Telegram reminders, which are in development and off by default.

| Record | What it holds |
|---|---|
| `Contact` | One person connected to one patient: `state`, `chat` (their Telegram chat), `updates` (`summary`, `hour`, `none`), `off` (the patient turned them off), `agreed_at`. A link's code is stored only as a hash |
| `Prompt` | A bot message with buttons: `kind`, which doses or medicines it is about, and what it shows now. Deleted after 7 days |
| `Outbox` | A message to the family: `kind`, `text`, `state` (`waiting`, `sending`, `sent`, `failed`, `withdrawn`). Its id stops repeats |

`reminders_to` on the patient names who gets the reminders. Empty means the patient.

## The medicine trail

| Record | What it holds |
|---|---|
| `Prescription` | `doctor`, `date`, `confirmed_by`, and the photo's file type. Each `LISTS` link has the dose and timing as written |
| `Doctor` | One per patient and name, so two families never share a doctor record |
| `Question` | Only the answer to a question: `state` (`hidden`, `answered`, `open`) and `note`. The questions themselves are worked out each time |

## Entries in the care feed

`Symptom` and `Event`, each with `id`, `timestamp`, `logged_by` and `message_id`. A dose has at most one event, with the
id `dose:<dose id>`, so correcting an answer replaces the line instead of adding another.

## Older data

On start-up the backend repairs entries saved before patients had a time zone (they were local time labelled UTC). It
runs once per patient.
