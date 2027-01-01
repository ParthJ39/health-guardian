# Testing

```bash
python -m pytest
```

```bash
npm --prefix web test
```

No test calls OpenAI or Telegram, and none starts a server.

| Kind | How | Files |
|---|---|---|
| Rules | Plain functions | `test_danger.py`, `test_doses.py`, `test_medicine_list.py`, `test_trail.py` |
| Whole behaviour | In-memory store, fake clock, stand-in AI (`tests/fakes.py`) | `test_care.py`, `test_pipeline.py`, `test_medicine_setup.py`, `test_record_accuracy.py` |
| The bot | Fake Telegram with phones that can be read and tapped (`tests/bot_world.py`) | `test_bot_*.py`. `test_bot_week.py` runs seven days |
| Real database | The same `test_care.py` checks again on your Neo4j, plus a whole bot day in `test_bot_week.py` and the routes in `tests/test_api.py`. Uses a throwaway patient called `TEST-…` and removes it. Skipped if Neo4j is off | marked `neo4j` |
| Web rules | Run with the browser set to New York, so a time zone mistake shows | `web/tests/care.test.mjs` |

To run without a database: `python -m pytest -m "not neo4j"`.

## How well the AI reads messages

The tests above use a stand-in for the AI. This one calls OpenAI with invented messages in English, Hindi and a mix, and checks what
ends up in the record. It costs a little, so it runs only by hand:

```bash
python -m tests.ai_accuracy
```

**WRONG** means something was recorded that nobody said, which is the serious kind. **MISSED** means something said was not recorded.
Run it after changing the model or the instructions in `backend/services/llm_service.py`.
