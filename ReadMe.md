# Health Guardian

Health Guardian helps a family look after a parent or relative: what medicine they take, whether it was taken, how
they feel, and what to ask the doctor.

Most health trackers fail because somebody has to remember to open an app and type, every day. Health Guardian is
built around the opposite idea: **the system asks, and a person answers with one tap.**

Built for GDG Hack Mumbai 2026. Open source, and run on your own computer.

> **This is not a medical device.** It never diagnoses and never advises starting, stopping or changing a medicine. It
> is not an emergency service. Use invented patients only: there is no login yet, and consent and privacy are not
> designed. Telegram and OpenAI see the messages people write.

## Read more

| If you want to | Read |
|---|---|
| Install and run it | The rest of this page |
| Use it, screen by screen | [docs/using-it.md](docs/using-it.md) |
| Understand the whole system | [docs/how-it-works.md](docs/how-it-works.md) |
| See the logic of one feature, its rules and its tests | [docs/features/](docs/features/) |
| Call the API | [docs/api.md](docs/api.md) |
| Know what is stored | [docs/data-model.md](docs/data-model.md) |
| Run or read the tests | [docs/testing.md](docs/testing.md) |
| Know why it is built this way | [docs/decisions.md](docs/decisions.md) |
| See what was built, and when | [docs/progress.md](docs/progress.md) |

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

6. Optional: the reminder bot. In Telegram, open [@BotFather](https://t.me/BotFather), send `/newbot`, choose a name, and copy the
   token it gives you into `.env` as `TELEGRAM_BOT_TOKEN`. **Keep it secret:** whoever has it controls the bot. Restart the
   backend, then connect people on the About page ([how](docs/using-it.md#telegram)).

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

Reminders go out only while the backend runs and the computer is awake. Run only **one** backend at a time, and keep it on `127.0.0.1` (the default): there is no login, so anyone who can reach
it can read and change everything.

## Settings (`.env`)

| Name | Meaning | Default |
|---|---|---|
| `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | Your database | `bolt://localhost:7687`, `neo4j`, none |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | Reads messages and writes chat replies | none, `gpt-6-luna` |
| `TELEGRAM_BOT_TOKEN` | The reminder bot. Empty: everything else still works | none |
| `EMERGENCY_NUMBERS` | Shown whenever something sounds urgent | `112 or 108` |
| `DEFAULT_TIMEZONE` | For patients without their own time zone | `Asia/Kolkata` |

## Safety rules the code keeps

- **Clinical decisions are plain code.** The AI only turns words into facts and writes chat replies.
- **Only what a person confirmed is recorded.** "No reply" is never shown or counted as "missed".
- **Danger words are checked first**, with no AI and no database, so the emergency numbers appear even when both are down.
- **Nothing is lost silently.** If a message cannot be saved or understood, the person is told.

The danger words and the side-effect list are demos. A doctor must review them before anyone relies on them.

## The older Streamlit app

`frontend/` is the first version of the app, replaced by `web/` and waiting to be removed. Its voice button no longer
works. Do not run both: they use the same port.
