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
| `notice` | A dose could not be matched, or a medicine is not on the list | `text` |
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
| `PUT /api/patient/{id}` | Change `name`, `age`, `gender`, `emergency_contact`, `care_circle`, `timezone` |
| `POST /api/patient/{id}/conditions`, `DELETE …/conditions/{name}` | Conditions |

## Medicines

| Route | Does |
|---|---|
| `GET`, `POST /api/patient/{id}/medications` | List, add |
| `PUT`, `DELETE /api/patient/{id}/medications/{name}` | Change, remove (past doses stay) |
| `POST …/medications/{name}/taken` | Log one as-needed medicine |
| `GET /api/medication/{name}/side-effects`, `GET /api/medication/interactions?med1=&med2=` | From the demo list |

## Records and report

| Route | Does |
|---|---|
| `GET /api/patient/{id}/timeline?days=30` | Symptoms and events, newest first |
| `GET /api/patient/{id}/symptoms?start_date=&end_date=` | A bare date means the whole day |
| `POST /api/patient/{id}/symptoms`, `…/events` | Log directly, without the AI |
| `POST /api/report/generate?patient_id=&start_date=&end_date=&format=json` | Report. `format=pdf` for the file |
