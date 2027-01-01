# Health Guardian

Health Guardian helps a family look after a parent or relative: what medicine they take, whether it was taken, how
they feel, and what to ask the doctor.

- **Medicines:** see what is due today and mark each dose with a tap.
- **Updates:** write what happened in your own words, in English or Hindi. The app picks out symptoms, readings and doses.
- **Doctor visits:** save prescriptions from every doctor, see where they differ, and take the questions and a PDF report with you.

It runs on your own computer.

> **This is not a medical device.** It never diagnoses and never advises starting, stopping or changing a medicine. It
> is not an emergency service. Use invented patients only: there is no login yet, and consent and privacy are not
> designed. OpenAI sees the messages people write, prescription photos, and the health details needed to answer.

## Read more

| If you want to | Read |
|---|---|
| Install and run it | The rest of this page |
| Use it, screen by screen | [docs/using-it.md](docs/using-it.md) |
| Understand the whole system | [docs/how-it-works.md](docs/how-it-works.md) |
| Call the API | [docs/api.md](docs/api.md) |
| Know what is stored | [docs/data-model.md](docs/data-model.md) |
| Run or read the tests | [docs/testing.md](docs/testing.md) |

## Install

You need Python 3.12 or newer (tested on 3.14), Node 22 or newer, [Neo4j Desktop](https://neo4j.com/download/) and an OpenAI API key.

1. In Neo4j Desktop, create a local instance, set its password and start it.
2. Get the code and its packages:

   ```bash
   git clone https://github.com/ParthJ39/health-guardian.git
   cd health-guardian
   pip install -r requirements.txt
   npm --prefix web install
   ```

3. Create your settings file, then open `.env` and fill in `NEO4J_PASSWORD` and `OPENAI_API_KEY`:

   ```bash
   cp .env.example .env
   ```

4. Load the database rules and two invented patients with a month of history:

   ```bash
   bash data_ingestion.sh
   ```

   Running this again resets the two demo patients and **erases anything logged for them**. Other patients are kept.

5. Optional, recommended in India: load the medicine list, so medicines can be found by typing a few letters. Read the
   licence it prints first, then add `--accept-licence`:

   ```bash
   python data/import_medicines.py --download
   ```

## Run

In one terminal, the backend:

```bash
uvicorn backend.main:app --port 8010
```

In a second terminal, the web app:

```bash
npm --prefix web run dev
```

Open http://localhost:8501. The API describes itself at http://localhost:8010/docs.

Keep the backend on `127.0.0.1` (the default): there is no login, so anyone who can reach it can read and change everything.

## Settings (`.env`)

| Name | Meaning | Default |
|---|---|---|
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Your database | `bolt://localhost:7687`, `neo4j`, none |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Reads messages and prescription photos, writes chat replies | none, `gpt-6-luna` |
| `EMERGENCY_NUMBERS` | Shown whenever something sounds urgent | `112 or 108` |
| `DEFAULT_TIMEZONE` | For patients without their own time zone | `Asia/Kolkata` |

## Safety rules the code keeps

- **Clinical decisions are plain code.** The AI only turns words into facts and writes chat replies.
- **Only what a person confirmed is recorded.** An unmarked dose is never shown or counted as "missed".
- **Danger words are checked first**, with no AI and no database, so the emergency numbers appear even when both are down.
- **Nothing is lost silently.** If a message cannot be saved or understood, the person is told.

The danger words and the side-effect list are demos. A doctor must review them before anyone relies on them.
