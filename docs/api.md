# API

Base address `http://localhost:8010`. Every route with its exact fields is at `/docs` while the backend runs. This page
says what they are for. There is no login: keep the backend on `127.0.0.1`.

Errors come back as `{"detail": "words"}` with 400 (bad request), 404 (not found) or 422 (wrong fields).

## Chat

`WS /ws/chat/{session_id}`. Send:

```json
{"message": "Papa felt dizzy after breakfast", "patient_id": "PAT001", "logged_by": "Linda", "chat_history": []}
```

Replies arrive in this order. Each is one JSON object with a `type`:

| `type` | When | Fields |
|---|---|---|
| `urgent` | Danger words found, or triage says high. Sent before anything else when words match | `level`, `text` |
| `metadata` | Once | `status` (`saved`, `unread`, `not_saved`), `logged`, `unclear`, `unknown`, `message_id` |
| `notice` | The family was alerted (or nobody could be), a dose could not be matched or sounds like someone else's, or a medicine is not on the list | `text` |
| `content` | The reply, in pieces | `chunk` |
| `end` | Always last | |

Only show "saved" when `status` is `saved`. `POST /api/chat` does the same in one response.

## Doses

| Route | Does |
|---|---|
| `GET /api/patient/{id}/doses?date_from=&date_to=` | Dose records on the patient's days. Today if no dates |
| `PUT /api/patient/{id}/doses` | Answer one dose |

```json
{"dose_id": "PAT001|Metformin|2026-12-31|08:00", "status": "taken", "logged_by": "Linda"}
```

`status` is `taken`, `skipped`, `not_sure`, or `waiting` to clear a wrong tap. Sending the same answer twice changes nothing.

## Patients

| Route | Does |
|---|---|
| `GET /api/patients`, `GET /api/patient/{id}` | List; one with conditions |
| `POST /api/patient` | Add |
| `PUT /api/patient/{id}` | Change `name`, `age`, `gender`, `emergency_contact`, `care_circle`, `timezone`, `usual_times` |
| `POST /api/patient/{id}/conditions`, `DELETE …/conditions/{name}` | Conditions |

## Medicines

| Route | Does |
|---|---|
| `GET /api/medicine-list/search?q=dolo 650` | Find a medicine. `available` is false until the list is loaded |
| `GET /api/patient/{id}/medications` | List, each with `label`, `schedule_text` and `confirm` |
| `POST /api/patient/{id}/medications` | Add. 409 if already on the list |
| `PUT /api/patient/{id}/medications/{name}` | Change. A new schedule may wait in `pending` for a yes |
| `DELETE /api/patient/{id}/medications/{name}` | Remove. Past doses stay |
| `POST …/medications/{name}/taken` | Log one as-needed medicine |
| `GET /api/medication/{name}/side-effects`, `GET /api/medication/interactions?med1=&med2=` | From the demo list |

```json
{"name": "Dolo", "dosage": "650 mg", "ingredient": "paracetamol", "time_schedule": ["08:00", "20:00"],
 "repeat": "daily", "weekdays": [], "end_date": "", "food": "after", "prescribing_doctor": "Dr. Rao", "logged_by": "Linda"}
```

`repeat` is `daily`, `weekdays` (with `weekdays`, 0 is Monday) or `as_needed`.

## The bot

Telegram reminders are in development and off by default.

| Route | Does |
|---|---|
| `GET /api/patient/{id}/contacts` | `enabled`, `reminders_to`, and each person's `state`: `none`, `invited`, `pending`, `active`, `stopped`, `blocked` |
| `POST /api/patient/{id}/contacts/link` | `{"name": "Linda"}` gives `{"link", "expires"}`. 409 without a bot token, 502 if Telegram can't be reached |
| `PUT /api/patient/{id}/contacts/reminders` | `{"name": "Linda"}` chooses the one person who gets the reminders |
| `POST /api/patient/{id}/contacts/disconnect` | `{"name": "Linda"}` stops all messages to them |

## Prescriptions and questions

| Route | Does |
|---|---|
| `POST /api/prescriptions/read` | Form field `file`, a photo. Returns a draft: `doctor`, `date`, `medicines`. **Saves nothing** |
| `POST /api/patient/{id}/prescriptions` | Form fields `prescription` (JSON below) and, if you have it, `photo`. 400 unless every line has `confirmed: true` |
| `GET /api/patient/{id}/prescriptions` | Newest first |
| `GET …/prescriptions/{rx}/photo`, `DELETE …/prescriptions/{rx}` | The photo; remove both |
| `GET /api/patient/{id}/doctor-questions` | `questions` (each with `title`, `question`, `chain`, `state`), `taking`, `reported` |
| `PUT /api/patient/{id}/doctor-questions/{question}` | `{"state": "answered", "note": "500 mg is right"}`. Also `hidden` or `open` |

```json
{"doctor": "Dr. Rao", "date": "2026-12-01", "logged_by": "Linda",
 "medicines": [{"name": "Glycomet", "dosage": "500 mg", "timing": "1-0-1", "ingredient": "metformin", "confirmed": true}]}
```

## Records and report

| Route | Does |
|---|---|
| `GET /api/patient/{id}/timeline?days=30` | Symptoms and events, newest first |
| `GET /api/patient/{id}/symptoms?start_date=&end_date=` | A bare date means the whole day |
| `POST /api/patient/{id}/symptoms`, `…/events` | Log directly, without the AI |
| `POST /api/report/generate?patient_id=&start_date=&end_date=&format=json` | Report. `format=pdf` for the file |
