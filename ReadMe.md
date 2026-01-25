# Family Health Guardian

**Intelligent AI-Powered Health Monitoring System**  
Designed for individuals, families, and caregivers managing one or multiple health conditions.

Health Guardian bridges the gap between medical history and daily care by transforming fragmented health data into a structured, explainable system powered by AI and Knowledge Graphs.

It acts as a continuous health companion — tracking medications, symptoms, daily well-being, and historical patterns — so users and caregivers don’t have to rely on memory alone.

---

## Why Health Guardian

Managing health is not limited to doctor visits. Most health outcomes are shaped by what happens **between** appointments:

- Missed or delayed medications  
- Symptoms that appear and fade  
- Subtle reactions to specific medicines  
- Low-energy or difficult days that go undocumented  

Health Guardian is built for people who:
- Live with chronic or recurring health conditions  
- Take multiple medications  
- Care for elderly parents or family members  
- Want a clearer, long-term picture of their health  

The system learns from historical patterns and helps anticipate what a user might experience after taking certain medications by grounding insights in previously observed data and known medical relationships.

---

## Key Features

### 1. Intelligent Knowledge Graph

- **Graph-Based Storage**  
  Medical data is stored as connected entities (Patient → Condition → Medication → Side Effect → Event), enabling relationship-based reasoning rather than isolated records.

- **Structured Grounding**  
  AI responses are generated using structured data retrieved from the Neo4j graph, ensuring consistency and explainability.

- **Relationship Awareness**  
  Supports reasoning over medication effects, symptom recurrence, adherence behavior, and longitudinal health context.

---

### 2. AI Health Assistant (Guardian Agent)

- **Context-Aware Conversations**  
  The assistant has access to the user’s complete structured medical history.

- **Entity Extraction**  
  Automatically extracts symptoms, medications, timings, and events from natural language inputs.

- **Safety-First Design**  
  - No medical diagnosis  
  - No dosage changes  
  - No unverified claims  
  - Red-flag symptom escalation  

Responses include confidence indicators and are backed by retrieved structured data.

---

### 3. Holistic Health Dashboard

- **Unified Overview**  
  Medications, recent symptoms, adherence status, and alerts in one view.

- **Health Score (0–100)**  
  Dynamically calculated using:
  - Medication adherence  
  - Symptom severity  
  - Frequency of low days  
  - Recent health events  

- **Smart Alerts**  
  Highlights missed medications and concerning trends early.

---

### 4. Timeline & Traceability

- **Chronological Health History**  
  A unified timeline showing:
  - Medication taken or missed  
  - Symptoms  
  - Mood and energy levels  
  - Uploaded reports or prescriptions  

- **Trend Analysis**  
  Visual summaries over 7, 14, and 30 days to identify recurring patterns.

---

### 5. Doctor-Ready Reporting

- **One-Click PDF Reports**  
  Structured summaries designed for clinical review.

- **Report Contents**
  - Patient profile  
  - Active medications  
  - Adherence statistics  
  - Symptom timelines  
  - Identified patterns  
  - Questions for discussion with doctors (not advice)  

Reports combine deterministic records with clearly labeled AI-generated summaries.

---

## Technology Stack

### Frontend
- Streamlit – Python-native UI
- Plotly / Matplotlib – Interactive charts and timelines
- Custom styling for a clean, medical-grade interface

### Backend
- FastAPI – High-performance async API
- Pydantic – Strict data validation
- WebSockets – Real-time chat interactions

### Database
- Neo4j Graph Database
- Cypher Query Language

### AI & Agents
- Google Gemini (1.5 Flash / Pro) – Multimodal understanding
- Google Agent Development Kit (ADK) – Tool-based agent orchestration
- GraphRAG – Retrieval-Augmented Generation using graph context

---

## System Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                      Streamlit UI                           │
│  ┌──────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐      │
│  │Dashboard │ │Daily Log │ │Timeline  │ │ Reports  │      │
│  └──────────┘ └──────────┘ └──────────┘ └──────────┘      │
│             ┌──────────┐   ┌──────────┐                   │
│             │ Profile  │   │Graph View│                   │
│             └──────────┘   └──────────┘                   │
└────────────────────────┬────────────────────────────────────┘
                         │ REST/WebSocket
┌────────────────────────┼────────────────────────────────────┐
│                    FastAPI Gateway                          │
│  ┌────────────────────┴────────────────────┐               │
│  │  /chat (WebSocket) │ /upload │ /report  │               │
│  │  /api (CRUD: Patient, Meds, Events)     │               │
│  └────────────────────┬────────────────────┘               │
└────────────────────────┼────────────────────────────────────┘
                         │
┌────────────────────────┼────────────────────────────────────┐
│              Google ADK Guardian Agent                      │
│                                                              │
│  ┌──────────────────┐         ┌──────────────────┐         │
│  │  Intent Router   │────────▶│  Tool Executor   │         │
│  │  - Chat          │         │  - GraphTool     │         │
│  │  - Symptom Log   │         │  - EntityExtract │         │
│  │  - Med Check     │         │  - AlertCheck    │         │
│  └──────────────────┘         └──────────────────┘         │
│           │                            │                    │
│           │                            │                    │
│           ▼                            ▼                    │
│  ┌─────────────────┐         ┌──────────────────┐          │
│  │ Gemini 3 Flash  │         │   Neo4j Graph    │          │
│  │ - Entity Extract│         │   - Patient      │          │
│  │ - Audio→Text    │         │   - Medications  │          │
│  │ - Image→Data    │         │   - Symptoms     │          │
│  └─────────────────┘         │   - Side Effects │          │
│                               └──────────────────┘          │
└─────────────────────────────────────────────────────────────┘
```


### Prerequisites

- Python 3.10 or higher  
- Neo4j Database (Neo4j Desktop or AuraDB)  
- Google Gemini API key  

---

### Steps: Clone the Repository

```bash
git clone https://github.com/your-repo/health-guardian.git
cd health-guardian

python -m venv venv
# macOS / Linux
source venv/bin/activate
# Windows
.\venv\Scripts\activate

pip install -r requirements.txt

NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=your_password

GOOGLE_API_KEY=your_gemini_api_key
GEMINI_MODEL=gemini-1.5-flash

DEBUG_MODE=True

python data/seed_demo_data.py
uvicorn backend.main:app --reload --host 0.0.0.0 --port 8000
streamlit run frontend/app.py

backend/    # FastAPI backend, agents, graph tools
frontend/   # Streamlit UI
data/       # Graph schema and seed scripts
docs/       # Documentation and diagrams

```
### Information regarding Health Guardian

Safety and Limitations
Health Guardian does not provide medical diagnoses or treatment advice.
AI-generated summaries are clearly labeled.
The system prioritizes structured data and avoids speculation when information is unavailable.

Hackathon Context
Built for GDG Hack Mumbai 2026.

Health Guardian demonstrates:
Responsible use of Large Language Models
Structured, explainable AI design
Practical healthcare applicability
A clear bridge between daily health tracking and clinical review

