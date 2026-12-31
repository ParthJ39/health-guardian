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
| Rules | Plain functions | `tests/test_danger.py`, `tests/test_doses.py` |
| Whole behaviour | In-memory store, fake clock, stand-in AI (`tests/fakes.py`) | `tests/test_care.py`, `tests/test_pipeline.py` |
| Real database | The same `test_care.py` checks again on your Neo4j, plus every route in `tests/test_api.py`. Uses a throwaway patient called `TEST-…` and removes it. Skipped if Neo4j is off | marked `neo4j` |
| Web rules | Run with the browser set to New York, so a time zone mistake shows | `web/tests/care.test.mjs` |

To run without a database: `python -m pytest -m "not neo4j"`.

Each page in [features/](features/) ends with what its tests promise.
