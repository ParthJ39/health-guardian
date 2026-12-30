# Family Health Guardian

**An AI-powered, knowledge-graph-grounded health companion for individuals, families, and caregivers.**

Health Guardian turns fragmented day-to-day health data — medications, symptoms, moods, events — into a connected, queryable **Neo4j knowledge graph**, and layers a **safety-first conversational AI agent** on top of it. Instead of relying on memory between doctor visits, users (or the family members caring for them) log how they feel in plain language or by voice, and the system extracts structured data, links it to known medication side effects, raises alerts on red-flag symptoms, and produces doctor-ready reports.

Built for **GDG Hack Mumbai 2026**.

---

## Table of Contents

- [What It Does Today](#what-it-does-today)
- [Technology Stack](#technology-stack)
- [System Architecture](#system-architecture)
- [The Knowledge Graph (Data Model)](#the-knowledge-graph-data-model)
- [Request / Data Flow](#request--data-flow)
- [The Guardian Agent Pipeline](#the-guardian-agent-pipeline)
- [Backend API Reference](#backend-api-reference)
- [Frontend Pages](#frontend-pages)
- [Project Structure](#project-structure)
- [Setup & Installation](#setup--installation)
- [Configuration](#configuration)
- [Demo Data](#demo-data)
- [Safety Model & Limitations](#safety-model--limitations)
- [Known Gaps / Vestigial Code](#known-gaps--vestigial-code)

---

## What It Does Today

Every capability below is implemented and wired end-to-end (frontend → API → graph) unless explicitly marked otherwise.

| Capability | How it works |
|---|---|
| **Conversational health logging** | Natural-language chat over a **streaming WebSocket**; the agent extracts entities, logs them to the graph, and replies token-by-token. |
| **Voice notes** | Audio recorded in the browser → `/api/transcribe` → **Google Web Speech API** (via `SpeechRecognition`) → text, editable before sending. |
| **Entity extraction** | The local LLM parses free text into structured `symptoms`, `medications`, and `events` (JSON). |
| **Side-effect correlation** | Reported symptoms are cross-checked against each current medication's known side effects in the graph. |
| **Red-flag alerting** | A deterministic rule engine classifies symptoms into `low / medium / high / critical` and emits escalation guidance (e.g. "seek immediate medical attention"). |
| **Health Score (0–100)** | Computed in the dashboard from condition severity, polypharmacy load, recent symptom severity, and missed-medication events. |
| **Medication adherence** | "Mark taken" logs an event; today's adherence is queried back per medication. |
| **Timeline & trends** | Symptoms + events over 7/14/30/90 days, with pie/bar charts and recurring-symptom analysis. |
| **Knowledge-graph visualization** | 4 interactive NetworkX + Plotly graph views (full network, medication→side-effects, recent activity, conditions↔symptoms). |
| **Profile CRUD** | Add/delete conditions and medications, view full medication metadata. |
| **Doctor-ready PDF reports** | ReportLab-generated multi-section PDF (profile, meds, symptom summary, events) + JSON export. |
| **Multi-patient support** | Switch between patient profiles; onboard new patients with a guided 2-step flow. |

---

## Technology Stack

### Frontend
- **Streamlit** — Python-native multi-page UI
- **Plotly** + **NetworkX** — interactive charts and knowledge-graph network rendering
- **streamlit-mic-recorder / audio input** — browser voice capture
- Custom CSS (`frontend/utils/styles.py`) — severity badges, activity cards, medical-grade styling

### Backend
- **FastAPI** — async REST API + WebSocket gateway
- **Pydantic** — strict request/response validation
- **WebSockets** (`/ws/chat/{session_id}`) — real-time streaming chat
- **httpx / requests** — async + sync calls to the LLM runtime

### Database
- **Neo4j** — graph database (Bolt protocol)
- **Cypher** — schema, seeding, and all queries

### AI & Speech
- **Ollama** running **`qwen3:8b`** locally — entity extraction + conversational responses *(configurable via `OLLAMA_MODEL`)*
- **SpeechRecognition** → **Google Web Speech API** — audio transcription
- **GraphRAG pattern** — responses are grounded in structured context retrieved from Neo4j before generation

### Reporting
- **ReportLab** — in-memory PDF generation

> **Note:** Earlier iterations targeted Google Gemini + the Google ADK. The current codebase runs a **local Ollama LLM** instead. See [Known Gaps / Vestigial Code](#known-gaps--vestigial-code) for the Gemini remnants.

---

## System Architecture

```
┌──────────────────────────────────────────────────────────────────────┐
│                          Streamlit Frontend                            │
│  Dashboard │ Daily Log │ Timeline │ Reports │ Profile │ Graph │ NewPt  │
│        │                    │                                          │
│   REST (api_client)     WebSocket (chat, streaming)                    │
└────────┼────────────────────┼─────────────────────────────────────────┘
         │                    │
┌────────▼────────────────────▼─────────────────────────────────────────┐
│                         FastAPI Gateway (backend/main.py)              │
│   /api/* REST  ·  /ws/chat/{id} WebSocket  ·  /api/transcribe          │
│   routers: api/chat.py (REST chat)   api/crud.py (meds/conditions)     │
└────────┬───────────────────────────────────┬──────────────────────────┘
         │                                    │
┌────────▼──────────────────┐    ┌────────────▼──────────────────────────┐
│      Guardian Agent        │    │           Services                     │
│  (orchestrator)            │    │                                        │
│   1. EntityExtractor  ─────┼───▶│  LLMService  ──HTTP──▶  Ollama (qwen3) │
│   2. GraphTool             │    │  AudioTranscriber ──▶  Google Speech   │
│   3. AlertChecker          │    │  Neo4jService  ──Bolt──▶  Neo4j Graph  │
│   4. log to graph          │    │  PDFGenerator (ReportLab)              │
│   5. stream LLM response   │    │                                        │
└────────────────────────────┘    └────────────────────────────────────────┘
```

**Design notes**
- All services are **lazy singletons** (`get_*()` factory functions).
- The "agent" is a **hand-rolled deterministic orchestrator** (not an autonomous tool-calling loop): it runs a fixed 5-step pipeline. This keeps behavior predictable and auditable — important for a health context.
- The LLM is used only for **(a) entity extraction** and **(b) final response generation**. All clinical logic (alerts, side-effect matching, scoring) is **deterministic code**, not the model.

---

## The Knowledge Graph (Data Model)

Defined in [data/schema.cypher](data/schema.cypher), accessed via [backend/services/neo4j_service.py](backend/services/neo4j_service.py).

### Node Labels

| Node | Key properties |
|---|---|
| **Patient** | `id` (unique), `name`, `age`, `gender`, `created_at`, `emergency_contact` |
| **Medication** | `name` (unique), `generic_name`, `dosage`, `frequency`, `route`, `purpose` |
| **Condition** | `name` (unique), `icd10_code`, `description` |
| **Symptom** | `name`, `severity`, `timestamp`, `duration`, `description`, `context` |
| **SideEffect** | `name` (unique), `frequency` (common/uncommon/rare), `severity` |
| **Event** | `type`, `description`, `timestamp`, `alert_level`, `metadata` |

### Relationships

```
(Patient)-[:HAS_CONDITION {diagnosed_date, severity, notes}]->(Condition)
(Patient)-[:TAKES {start_date, time_schedule, prescribing_doctor, active}]->(Medication)
(Patient)-[:EXPERIENCED {date, severity}]->(Symptom)
(Patient)-[:HAS_EVENT]->(Event)
(Medication)-[:CAUSES {probability, severity}]->(SideEffect)
(Medication)-[:INTERACTS_WITH {severity, description}]->(Medication)
(Condition)-[:TREATED_BY]->(Medication)
(Symptom)-[:POSSIBLY_CAUSED_BY]->(Medication)
(Symptom)-[:RELATED_TO]->(SideEffect)
```

### Constraints & Indexes
- **Unique constraints:** `Patient.id`, `Medication.name`, `Condition.name`, `SideEffect.name`
- **Indexes:** `Patient.name`, `Medication.generic_name`, `Symptom.name`, `Symptom.timestamp`, `Event.timestamp`, `Event.type`

### Seeded reference data
The schema bootstraps a small clinical knowledge base: 10 common side effects, 5 conditions (Hypertension, Type 2 Diabetes, Heart Disease, Asthma, Arthritis), 4 medications (Lisinopril, Metformin, Simvastatin, Aspirin) with `CAUSES` links, a Lisinopril↔Aspirin interaction, and `TREATED_BY` links.

---

## Request / Data Flow

### Chat (WebSocket, streaming) — the primary flow

```
User types/speaks in Daily Log
   │
   ▼
Frontend opens/uses ws://…/ws/chat/{session_id}
   sends { message, patient_id, chat_history }
   │
   ▼
ConnectionManager.process_chat_message_stream()
   │
   ▼
GuardianAgent.process_message_stream():
   1. EntityExtractor  → LLM extracts {symptoms, medications, events}
   2. GraphTool        → fetch current meds + conditions from Neo4j
                       → match symptoms against medication side effects
   3. AlertChecker     → classify each symptom (low→critical)
   4. Neo4jService     → log symptoms + medication events to the graph
   5. yield { type: "metadata", entities, logged, context }   ◀── sent first
   6. LLMService.generate_response_stream()  → Ollama, stream=True
        → yield { type: "content", chunk } repeatedly
   │
   ▼
Server sends { type: "end" }
Frontend renders streamed text + shows extracted entities & alerts
```

### Voice flow
`browser audio → POST /api/transcribe → SpeechRecognition (Google Web Speech) → text → user edits → sent through the chat flow above.`

### Report flow
`POST /api/report/generate → Neo4jService (patient, meds, symptoms, timeline) → LLM summary → ReportLab PDF or JSON.`

---

## The Guardian Agent Pipeline

[backend/agents/guardian_agent.py](backend/agents/guardian_agent.py) orchestrates three tools and two services in a fixed sequence (both a blocking `process_message` and a streaming `process_message_stream` variant exist):

1. **EntityExtractor** ([tools/entity_extractor.py](backend/agents/tools/entity_extractor.py)) — wraps the LLM to parse text into structured entities; also computes a keyword-based `urgency` level.
2. **GraphTool** ([tools/graph_tool.py](backend/agents/tools/graph_tool.py)) — read interface to Neo4j. Supports `get_patient`, `get_medications`, `get_side_effects`, `check_interactions`, `get_patient_timeline`, `get_symptoms`.
3. **AlertChecker** ([tools/alert_checker.py](backend/agents/tools/alert_checker.py)) — **deterministic** symptom triage against curated critical/high/moderate symptom lists, returning an `alert_level` + recommendation + action.
4. **Logging** — extracted symptoms and medication events are written to the graph via `Neo4jService`.
5. **Response generation** — the assembled context (meds, conditions, potential side effects, alerts) is passed with the [system prompt](backend/agents/prompts/system_prompts.py) to the LLM, which streams back an empathetic, grounded reply.

The system prompt (`GUARDIAN_SYSTEM_INSTRUCTION`) enforces the safety contract: ground answers in graph context, **never diagnose**, **never change/stop medications**, escalate critical symptoms, stay warm and jargon-free.

---

## Backend API Reference

Base URL: `http://localhost:8000`. Interactive docs at `/docs`.

### Health
| Method | Path | Description |
|---|---|---|
| GET | `/` | Welcome / links |
| GET | `/health` | Health check |

### Chat & Voice
| Method | Path | Description |
|---|---|---|
| WS | `/ws/chat/{session_id}` | **Streaming chat** (metadata → content chunks → end) |
| POST | `/api/chat` | Non-streaming chat (REST) |
| POST | `/api/transcribe` | Transcribe audio → `{ "text": ... }` |
| POST | `/api/chat/voice` | Transcribe + process in one call |

### Patients
| Method | Path | Description |
|---|---|---|
| GET | `/api/patients` | List all patients |
| GET | `/api/patient/{id}` | Patient + conditions |
| POST | `/api/patient` | Create patient |
| PUT | `/api/patient/{id}` | Update patient *(stubbed)* |

### Medications & Conditions
| Method | Path | Description |
|---|---|---|
| GET | `/api/patient/{id}/medications` | List medications |
| POST | `/api/patient/{id}/medications` | Add medication |
| PUT | `/api/patient/{id}/medications/{name}` | Update medication |
| DELETE | `/api/patient/{id}/medications/{name}` | Remove medication |
| POST | `/api/patient/{id}/medications/{name}/taken` | Log dose taken |
| GET | `/api/patient/{id}/medications/adherence/today` | Today's adherence |
| POST | `/api/patient/{id}/conditions` | Add condition |
| DELETE | `/api/patient/{id}/conditions/{name}` | Remove condition |
| GET | `/api/medication/{name}/side-effects` | Side effects |
| GET | `/api/medication/interactions?med1=&med2=` | Interaction check |

### Symptoms, Events, Timeline, Reports
| Method | Path | Description |
|---|---|---|
| POST | `/api/patient/{id}/symptoms` | Log symptom |
| GET | `/api/patient/{id}/symptoms` | Symptoms (date range) |
| POST | `/api/patient/{id}/events` | Log event |
| GET | `/api/patient/{id}/timeline?days=30` | Combined timeline |
| POST | `/api/upload/prescription` | Prescription OCR *(see gaps)* |
| POST | `/api/report/generate` | JSON or `?format=pdf` report |

---

## Frontend Pages

Streamlit multi-page app, entry point [frontend/app.py](frontend/app.py). A sidebar [patient_selector](frontend/components/patient_selector.py) switches the active patient; [session_manager](frontend/utils/session_manager.py) persists state and the WebSocket session across reruns.

| Page | Purpose |
|---|---|
| **1 · Dashboard** | Health Score (0–100) with breakdown, key metrics, today's medications with "Mark Taken", recent activity, personalized insights, conditions. |
| **2 · Daily Log** | **WebSocket streaming chat** + voice input, extracted-entity panel, side-effect/alert callouts, quick symptom/medication forms, suggested prompts. |
| **3 · Timeline** | 7/14/30/90-day event table, type pie chart, severity bar chart, recurring-symptom analysis, medication overview. |
| **4 · Reports** | Configurable date range + section toggles, preview, and **PDF download**. |
| **5 · Profile** | Tabs for personal info, conditions (add/delete), medications (add/delete) with full metadata. |
| **6 · Graph View** | 4 interactive knowledge-graph visualizations (NetworkX + Plotly). |
| **7 · New Patient** | 2-step onboarding: create profile → optionally seed initial meds/symptoms. |

All pages use **REST** via [api_client.py](frontend/utils/api_client.py) **except Daily Log chat**, which uses the streaming WebSocket.

---

## Project Structure

```
backend/
  main.py                     # FastAPI app: endpoints, WebSocket, startup/shutdown
  config.py                   # Pydantic settings (Neo4j, Ollama, API)
  websocket_handler.py        # ConnectionManager: WS sessions + streaming
  agents/
    guardian_agent.py         # 5-step orchestrator (blocking + streaming)
    prompts/system_prompts.py # GUARDIAN_SYSTEM_INSTRUCTION + extraction prompt
    tools/
      entity_extractor.py     # LLM-based entity parsing + urgency
      graph_tool.py           # Read interface to Neo4j (6 query types)
      alert_checker.py         # Deterministic symptom triage
  api/
    chat.py                   # POST /api/chat (REST)
    crud.py                   # Medication & condition CRUD, adherence
  services/
    llm_service.py            # Ollama client (extract / generate / stream)
    neo4j_service.py          # All graph reads/writes + type serialization
    neo4j_crud_methods.py     # (legacy duplicate of CRUD methods)
  models/                     # Pydantic: patient, medication, symptom, event
  utils/
    audio_transcriber.py      # SpeechRecognition → Google Web Speech
    pdf_generator.py          # ReportLab PDF builder

frontend/
  app.py                      # Streamlit entry / landing
  pages/                      # 1_Dashboard … 7_New_Patient
  components/patient_selector.py
  utils/                      # api_client, session_manager, styles

data/
  schema.cypher               # Graph schema + reference knowledge base
  load_schema.py              # Apply schema to Neo4j
  seed_all_patients.py        # Load demo patients from JSON
  demo_patient.json           # Robert Chen (PAT001)
  demo_patient_2.json         # Meera Nair (ALZ001)

data_ingestion.sh             # load_schema.py + seed_all_patients.py
requirements.txt
```

---

## Setup & Installation

### Prerequisites
- **Python 3.10+**
- **Neo4j** (Desktop or AuraDB) running and reachable
- **Ollama** installed with the chat model pulled:
  ```bash
  ollama pull qwen3:8b
  ```
- Internet access (audio transcription uses Google's Web Speech API)

### Install
```bash
git clone <repo-url>
cd gdg-mumbai-health-guardian

python -m venv venv
# Windows
.\venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

> The `requirements.txt` does not yet pin `SpeechRecognition`. Install it explicitly if needed: `pip install SpeechRecognition`.

### Seed the graph
```bash
# Loads schema + reference data, then both demo patients
bash data_ingestion.sh
#   or run individually:
python data/load_schema.py
python data/seed_all_patients.py
```

### Run
```bash
# Backend (terminal 1)
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000

# Frontend (terminal 2)
streamlit run frontend/app.py
```

Backend: `http://localhost:8000` (docs at `/docs`) · Frontend: `http://localhost:8501`

---

## Configuration

Create a `.env` in the project root ([backend/config.py](backend/config.py) reads these):

```env
# Neo4j
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password

# Ollama (local LLM)
OLLAMA_URL=http://localhost:11434/api/chat
OLLAMA_MODEL=qwen3:8b

# API
API_HOST=0.0.0.0
API_PORT=8000
DEBUG_MODE=True

# Agent
AGENT_TEMPERATURE=0.7
MAX_GRAPH_QUERIES=5
SESSION_TIMEOUT=3600
MAX_UPLOAD_SIZE=10485760
```

---

## Demo Data

Two realistic profiles ship with the project:

- **PAT001 — Robert Chen**, 68 M. Hypertension + Type 2 Diabetes. On Lisinopril, Metformin, Aspirin. Symptom/event history (dizziness, headache, nausea, fatigue, a doctor visit, a missed dose, a BP reading) with per-medication adherence stats.
- **ALZ001 — Meera Nair**, 74 F. Alzheimer's (moderate) + Hypertension. On Donepezil, Memantine, Amlodipine, Melatonin. History includes confusion, sundowning/sleep disturbance, agitation, a safety incident, and an MMSE 19/30 visit — a caregiver-oriented scenario.

The seed script wipes and reloads each patient idempotently, `MERGE`-ing shared reference nodes (conditions, medications) and creating per-patient symptoms/events.

---

## Safety Model & Limitations

Health Guardian is a **tracking and communication aid, not a medical device**.

- It **does not diagnose** and **never recommends starting, stopping, or changing medications**.
- Clinical triage (alert levels, side-effect matching, health score) is **deterministic code**, not LLM output — so it is auditable and reproducible.
- The LLM only rephrases grounded context empathetically; AI-generated text in reports is clearly labeled.
- Critical symptoms trigger explicit "seek immediate medical attention" guidance.
- When data is missing, the system favors "consult your doctor" over speculation.

Always consult a qualified clinician for medical decisions.

---

## Known Gaps / Vestigial Code

For transparency (and contributors):

- **Gemini remnants in `llm_service.py`.** `process_audio`, `process_image` (prescription OCR), and `generate_summary` still reference the old Gemini SDK (`self.model`, `genai`) and are **not functional** under Ollama. As a result:
  - `POST /api/upload/prescription` and the AI summary inside `/api/report/generate` will error or return empty until ported to a vision-capable / local model.
  - Audio is transcribed by `AudioTranscriber` (Google Web Speech), **not** by the LLM — that path works.
- **`neo4j_crud_methods.py`** is a partial duplicate of methods that already live in `neo4j_service.py`; the service file is the source of truth.
- **`PUT /api/patient/{id}`** is stubbed (returns success without persisting).
- **`requirements.txt`** lists `google-generativeai` (legacy) and omits `SpeechRecognition`; no version pinning.
- **Google ADK** is referenced in older docs but **not used** — the agent is a custom orchestrator.

---

*Built for GDG Hack Mumbai 2026 — demonstrating responsible LLM use, explainable graph-grounded AI, and a practical bridge between daily health tracking and clinical review.*
