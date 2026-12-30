# Testing

| Tests | Cover | Do not cover |
| --- | --- | --- |
| `test_engine.py` | Limits, disagreements, repeated photos, refusals, tampering | Real speech or photos |
| `test_scenarios.py` | 14 simulated cases from `scenarios/scenarios.yaml` | Real technicians |
| `test_api.py` | A whole job through the server, image checks, bad requests | Many users at once |
| `test_voice.py` | Each speech service against a stand-in, falling back, demo labels, Hindi-English numbers, "nahi", confirming, correcting, and speech failures that must not get past the evidence rules | How well any service hears people |
| `test_check_secrets.py` | What the secret check blocks and allows | Every kind of secret |
| `e2e/test_browser.py` | The screens in Chromium: a disagreement, a lost signal, a photo with no time, recorded speech, demo speech | A real phone, camera or voice |

There are no accuracy figures yet, for speech or for photos.

## Run them

```bash
pytest --ignore=tests/e2e
```

The browser tests need the screens built and a browser for Playwright:

```bash
pip install -e ".[e2e]"
playwright install chromium
pytest tests/e2e
```

One more browser test plays a recording into the microphone and uses the real local model. It is skipped unless the model is
downloaded and `SPOKEN_WAV` is the full path of a WAV file that says "reading char point two ohm hai".

To use a Chromium you already have, set `CHROMIUM` to its path. To save screenshots, set `SHOTS` to an existing folder.
