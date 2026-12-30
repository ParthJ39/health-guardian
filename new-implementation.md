# Health Guardian — Implementation Audit & Roadmap

**Purpose:** Honestly assess what exists today, separate what is *done* from what is *partial* or *broken*, and lay out a concrete, phased plan to turn the hackathon prototype into an application real people (patients and caregivers) can depend on.

**Status legend**
- ✅ **Done** — implemented and wired end-to-end (UI → API → graph).
- 🟡 **Partial** — works but incomplete, brittle, or missing pieces.
- 🔴 **Broken / stubbed** — present in code but non-functional.
- ⬜ **Not started** — needed for a real product, not yet built.

---

## 1. Current State Analysis

### 1.1 Feature inventory

| Area | Feature | Status | Notes |
|---|---|---|---|
| **Chat** | Streaming WebSocket chat with the Guardian Agent | ✅ | Token-by-token, persists session across reruns. |
| **Chat** | Entity extraction (symptoms/meds/events → JSON) | 🟡 | Works on `qwen3:8b`, but relies on the model returning clean JSON — no schema enforcement, fragile parsing. |
| **Chat** | Side-effect correlation | ✅ | Deterministic match of symptoms vs each med's `CAUSES` side effects. |
| **Chat** | Red-flag alerting | ✅ | Deterministic keyword/severity triage (`low→critical`). |
| **Voice** | Audio → text | 🟡 | Google Web Speech via `SpeechRecognition` — needs internet, English-centric, no medical vocabulary tuning, no `.wav`-format guarantee from browser. |
| **Dashboard** | Health Score (0–100) | 🟡 | Heuristic computed **client-side in Streamlit**; not persisted, not explainable to a clinician, formula is ad-hoc. |
| **Dashboard** | Medication adherence (mark taken / today) | 🟡 | "Taken today" only; no schedule-aware "due/late/missed", no history view. |
| **Timeline** | 7/14/30/90-day events + charts | ✅ | Pie/bar/recurring-symptom analysis. |
| **Reports** | JSON + PDF (ReportLab) | 🟡 | PDF works; the **AI summary inside it is broken** (see 1.2). |
| **Profile** | Conditions CRUD | ✅ | Add/delete. |
| **Profile** | Medications CRUD | ✅ | Add/delete/update. |
| **Profile** | Edit personal info | 🔴 | `PUT /api/patient/{id}` is stubbed — returns success, persists nothing. |
| **Graph** | 4 NetworkX/Plotly visualizations | ✅ | Read-only views. |
| **Onboarding** | New patient 2-step flow | ✅ | Create + seed initial meds/symptoms. |
| **Multi-patient** | Switch profiles | ✅ | Via sidebar selector + session state. |
| **Prescription OCR** | Image → structured meds | 🔴 | `process_image` still calls Gemini SDK (`self.model`/`genai`) — errors under Ollama. |
| **Drug interactions** | `INTERACTS_WITH` lookup | 🟡 | API + graph data exist; **not surfaced** anywhere in the UI or agent flow. |

### 1.2 Broken / vestigial code (must address)

- **`backend/services/llm_service.py`** — `process_audio`, `process_image`, and `generate_summary` reference the removed Gemini SDK (`self.model`, `genai`). They will raise at runtime. Impact:
  - `POST /api/upload/prescription` → fails.
  - AI summary in `POST /api/report/generate` → fails (report still generates without it, but the call path errors).
- **`backend/services/neo4j_crud_methods.py`** — partial duplicate of `neo4j_service.py`; dead code, source of confusion.
- **`requirements.txt`** — lists legacy `google-generativeai`, **omits `SpeechRecognition`**, and pins nothing (non-reproducible builds).
- **`PUT /api/patient/{id}`** — stub.
- **No persisted Health Score / alerts** — recomputed in the frontend each load; the graph never records them.

### 1.3 Architecture & quality gaps

| Gap | Why it matters for real users |
|---|---|
| **No authentication / authorization** | Anyone can read/write any patient's data via the open API (`patient_id` in the URL, `CORS *`). Non-negotiable for health data. |
| **No multi-tenancy / user accounts** | "Patients" are global graph nodes with no owner. A family/caregiver model needs accounts and access control. |
| **No data encryption / privacy controls** | PHI stored in plaintext; no audit log, no consent, no export/delete. |
| **Hard-coded defaults** (`patient_id="PAT001"`) | Leaks demo assumptions into production paths. |
| **No tests** | `testing.ipynb` only; `pytest` is in requirements but unused. |
| **No input validation on LLM output** | JSON parsed with string slicing; a malformed response silently drops data. |
| **No error surfacing to users** | Failures log server-side and return generic messages. |
| **No deployment story** | No Dockerfile, no compose, no env separation, no migrations. |
| **Synchronous Neo4j calls in async handlers** | `neo4j_service` uses the blocking driver inside `async def`; will block the event loop under load. |
| **WebSocket auth / reconnection** | Session IDs are unauthenticated; reconnection is best-effort. |

---

## 2. What "the best version for real people" means

Two real user groups:

1. **The patient** — often older, possibly low digital literacy, may have cognitive impairment (one demo patient has Alzheimer's). Needs: dead-simple logging (voice first), reminders, reassurance, nothing scary or ambiguous.
2. **The caregiver / family** — manages one or more patients remotely. Needs: visibility, alerts pushed to them, shareable reports, confidence the data is private and correct.

A production-grade version must therefore prioritize, in order: **(1) safety & privacy, (2) reliability, (3) genuinely effortless input, (4) proactive value (reminders/alerts), (5) clinical shareability.**

---

## 3. Roadmap

### Phase 0 — Stabilize (make the prototype not lie) · ~1 week

Goal: everything the README claims actually works; no dead code.

- [ ] **Fix the LLM service.** Either:
  - (a) Re-implement `process_image` (prescription OCR) and `generate_summary` on a **local vision model** (e.g. `llava`/`qwen2.5-vl` via Ollama), or
  - (b) Make them gracefully degrade with explicit "feature unavailable" responses until ported.
- [ ] **Schema-constrained extraction.** Use Ollama's `format: json` / JSON-schema mode (or a Pydantic-validated retry loop) instead of string-slicing markdown fences. Drop nothing silently.
- [ ] **Implement `PUT /api/patient/{id}`** for real (Neo4j `SET`).
- [ ] **Delete `neo4j_crud_methods.py`**; consolidate on `neo4j_service.py`.
- [ ] **Pin `requirements.txt`**, add `SpeechRecognition`, remove `google-generativeai`. Split into `requirements.txt` + `requirements-dev.txt`.
- [ ] **Use the async Neo4j driver** (`AsyncGraphDatabase`) or run blocking calls in a threadpool (`run_in_executor`) so the event loop isn't blocked.
- [ ] **Surface the existing `INTERACTS_WITH` data**: add an interaction check to the agent pipeline and a "potential interactions" card on the dashboard.

### Phase 1 — Trust: auth, privacy, multi-tenancy · ~2 weeks

Goal: a stranger cannot read another person's health data.

- [ ] **User accounts & auth.** Add a `User` concept (email + password or OAuth). Issue JWTs; protect every `/api/*` route and the WebSocket handshake.
- [ ] **Ownership model in the graph.** `(User)-[:MANAGES {role}]->(Patient)`. Roles: `self`, `caregiver`, `viewer`. Every query scopes by the authenticated user's accessible patients — remove `patient_id` trust from the URL.
- [ ] **Lock down CORS** to known origins; remove `allow_origins=["*"]`.
- [ ] **Audit log.** Append-only `(:AuditEvent)` for every read/write of PHI (who, what, when).
- [ ] **Data lifecycle.** Export-my-data (JSON) and delete-my-data endpoints; consent flag on patient creation.
- [ ] **Secrets/config hardening.** No secrets in `.env` committed; validate required env at startup and fail fast.

### Phase 2 — Reliability & engineering hygiene · ~2 weeks

- [ ] **Test suite.** `pytest` + `pytest-asyncio`: unit-test `AlertChecker` (deterministic, high value), the scoring formula, the extraction parser, and Neo4j service methods against a test database. Add `httpx` API tests and a WebSocket test.
- [ ] **Structured error handling.** Typed exceptions → consistent error envelopes; user-friendly messages; Sentry/logging.
- [ ] **Containerize.** `Dockerfile` (backend), `Dockerfile` (frontend), `docker-compose.yml` (api + frontend + neo4j + ollama). One-command local bring-up.
- [ ] **CI.** GitHub Actions: lint (ruff), type-check (mypy), test, build images.
- [ ] **Move Health Score & alerts server-side**, persist them as graph nodes/properties so they're consistent across clients and reportable.
- [ ] **Schema migrations.** Version `schema.cypher`; idempotent migration runner.

### Phase 3 — Effortless input (the patient experience) · ~2–3 weeks

- [ ] **Voice-first logging upgrade.** Replace/augment Google Web Speech with **Whisper** (local `faster-whisper`) for offline, multilingual, medical-tolerant transcription. Normalize browser audio to the expected format server-side.
- [ ] **Multilingual support** (esp. for an India-first audience — Hindi/Marathi/regional). Detect language, transcribe, and respond in-kind.
- [ ] **Smart logging shortcuts.** One-tap "I took my morning meds", "Feeling fine today", photo-of-pill-strip.
- [ ] **Accessibility pass.** Large-text mode, high contrast, simplified caregiver-managed view for cognitively impaired patients.
- [ ] **Prescription OCR end-to-end** (from Phase 0 fix) → auto-populate medications with a confirmation step.

### Phase 4 — Proactive value: reminders, alerts, scheduling · ~2–3 weeks

- [ ] **Medication scheduling engine.** Use the `time_schedule` already on `TAKES`. Compute due/late/missed deterministically; nightly job to mark missed doses.
- [ ] **Reminders & notifications.** Push (web push / email / SMS via Twilio) to patient *and* caregiver. "Mom hasn't logged her 8pm Donepezil."
- [ ] **Caregiver alerting.** Critical-symptom and missed-dose escalation routed to the managing caregiver, not just shown on screen.
- [ ] **Trend detection.** Move recurring-symptom analysis server-side; flag deteriorating patterns ("dizziness 4× this week, up from 1×").

### Phase 5 — Clinical-grade reporting & sharing · ~1–2 weeks

- [ ] **Restore the AI report summary** on a working model, clearly labeled, with the deterministic data as the source of truth.
- [ ] **Shareable report links** (time-limited, revocable) for doctors — no account needed to view.
- [ ] **Standards alignment.** Map medications/conditions to **RxNorm / ICD-10 / SNOMED** codes (the graph already has an `icd10_code` field). Optional **FHIR** export for interoperability.
- [ ] **"Questions for your doctor"** generator grounded strictly in logged data.

### Phase 6 — Polish & scale · ongoing

- [ ] Move from Streamlit to a dedicated frontend (Next.js/React) **if** mobile/PWA and notifications become priorities — Streamlit is excellent for the prototype/caregiver dashboard but limiting for a patient-facing mobile app.
- [ ] PWA / offline logging with sync.
- [ ] Observability: metrics, tracing, dashboards.
- [ ] Load testing; connection pooling for Neo4j.

---

## 4. Prioritized "do this next" shortlist

If only the next 2 weeks matter, in order:

1. **Fix broken LLM paths + JSON-schema extraction** (Phase 0) — stop the app from lying.
2. **Authentication + ownership scoping** (Phase 1) — you cannot ship health data on an open API.
3. **Async Neo4j + a real test suite for `AlertChecker` and scoring** (Phase 2) — the safety-critical deterministic logic must be tested.
4. **Medication scheduling + reminders** (Phase 4) — this is the single feature that converts a "logbook" into a product people return to daily.

---

## 5. Architectural recommendations

- **Keep the deterministic-clinical / generative-empathetic split.** It's the project's best design decision: all triage, scoring, interaction, and adherence logic stays in auditable code; the LLM only phrases grounded context. Preserve and *strengthen* this boundary as features grow.
- **Make the graph the single source of truth.** Today the Health Score and alerts live only in the frontend. Persist derived facts as nodes/relationships so every surface (dashboard, report, caregiver alert) agrees.
- **Introduce a service/repository layer boundary** so the API, the agent, and background jobs all reach Neo4j through one tested interface (extend `neo4j_service.py`, retire the duplicate).
- **Treat the LLM as swappable.** `LLMService` already abstracts the runtime; formalize a provider interface so Ollama (local/private — ideal for PHI) can coexist with a hosted fallback without touching the agent.
- **Privacy by design.** For health data, prefer the **local Ollama** path — PHI never leaves the deployment. Make any hosted-model use explicit and consented.

---

## 6. Definition of "production-ready for real people"

A checklist to call this done:

- [ ] A user can only ever see patients they're authorized for.
- [ ] PHI is encrypted at rest and in transit; there's an audit trail; users can export/delete their data.
- [ ] Every README claim is backed by working, tested code.
- [ ] A caregiver gets notified when a dose is missed or a critical symptom is logged.
- [ ] A patient can log a symptom by voice in their own language in under 10 seconds.
- [ ] A doctor can open a shared, time-limited report without an account.
- [ ] The system degrades gracefully (clear messages) when the LLM, transcription, or DB is down.
- [ ] One command spins up the full stack; CI is green on every push.

---

*This document reflects the codebase as of the current `main` branch. Update the status table as phases land.*
