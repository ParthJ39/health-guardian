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
  P -->|HAS_CONDITION| C((Condition))
  M -->|CAUSES| SE((SideEffect))
  M -->|INTERACTS_WITH| M
```

**Shared or personal?** `Medication`, `Condition` and `SideEffect` are shared by all patients. Everything about how one
person takes a medicine sits on their own `TAKES` link, so two people on the same medicine never share a dose.

## How someone takes a medicine (`TAKES`)

`dosage`, `time_schedule`, `repeat`, `weekdays`, `end_date`, `food`, `brand`, `ingredient`, `prescribing_doctor`, plus `confirm` and
`pending` ([what they mean](features/2-medicine-setup.md#the-logic)) and `effective_from`, the moment the current schedule began.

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
`failed` or `corrected`. Entries made from it carry its id, so "That's wrong" can remove them and keep the words.

## Entries in the care feed

`Symptom` and `Event`, each with `id`, `timestamp`, `logged_by` and `message_id`. A dose has at most one event, with the
id `dose:<dose id>`, so correcting an answer replaces the line instead of adding another.

## Older data

On start-up the backend repairs entries saved before patients had a time zone (they were local time labelled UTC). It
runs once per patient.
