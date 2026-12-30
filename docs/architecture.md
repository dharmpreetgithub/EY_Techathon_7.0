# Architecture

AI may read and phrase. Plain code decides. A person approves.

```mermaid
flowchart LR
  T[Technician phone screen] -->|words and photos| Q[Saved on the phone until sent]
  Q --> A[Server]
  A --> C[Speech and photo checks]
  C --> L[(Append-only record)]
  L --> E[Rules engine]
  P[Task pack] --> E
  E --> N[Next question]
  N --> T
  E --> R[Reviewer screen and dossier]
  R -->|accept, send back or take over| L
```

## Backend modules (`backend/pakka/`)

| Group | File | Job |
| --- | --- | --- |
| Data | `models.py` | Shared types: evidence, claims, statuses and reasons |
| Data | `pack.py` | Loads and checks a task pack |
| Data | `ledger.py` | Append-only record with chained hashes, in SQLite |
| Reading | `speech.py` | Finds numbers, "done", "not done" and doubt in the words |
| Reading | `voice/` | Separate listeners and speakers: faster-whisper on this computer, Azure, Sarvam and an older local engine. `choose.py` picks them from the settings |
| Reading | `script.py` | Writes the fixed Hindi wording in Devanagari for the voice |
| Reading | `photos.py` | Checks the image: format, blur, darkness, time and file fingerprint |
| Reading | `readers.py` | Says what a photo shows. Only the simulated reader exists so far |
| Deciding | `engine.py` | Gives each claim one status. Calls no model |
| Deciding | `questions.py` | Picks the most important open item and words the request |
| Deciding | `authority.py` | Declines questions only a qualified person may answer |
| Running | `session.py` | One case from opening to review |
| Running | `api.py` | Web server |

## Frontend modules (`frontend/src/`)

| File | Job |
| --- | --- |
| `Home.tsx`, `Worker.tsx`, `PhotoSheet.tsx` | Job list, technician screen, camera |
| `Review.tsx` | Reviewer screen and printable dossier |
| `queue.ts` | Keeps captures on the phone, in order, until the server has them |
| `voice.ts` | Records speech and plays replies, with browser speech or demo sentences when no service is set up |
| `api.ts`, `parts.tsx`, `main.tsx` | Server calls, shared pieces, page addresses |

## Rules

- Each claim is supported, contradicted, missing, unclear or expert only.
- Heard words are held until the technician confirms or corrects them. Both versions stay in the record.
- Speech alone never supports a claim.
- Low confidence can only make a claim unclear.
- When speech and photo disagree, only a different, later photo settles it.
- Readings from dials are always unclear.
- After two failed corrections, the item stays open for the reviewer and the job moves on.

## API

| Call | Does |
| --- | --- |
| `GET /api/health` | Says the server is up, and which photo reader is on |
| `GET /api/jobs`, `GET /api/cases` | Lists jobs and opened cases |
| `POST /api/cases` | Opens a job, or resumes it |
| `GET /api/cases/{id}` | Current state, next request, evidence and record check |
| `POST /api/cases/{id}/utterances`, `/audio`, `/photos` | Adds evidence. Resending the same id has no effect |
| `POST /api/cases/{id}/heard/{evidence}/drop` | Throws away held words, to say them again |
| `GET /api/cases/{id}/demo-speech` | The sample sentences for demo mode |
| `GET /api/cases/{id}/speech` | The newest reply as sound. It can't voice any other text |
| `POST /api/cases/{id}/skip`, `/submit`, `/review` | Leaves an item open, sends to the reviewer, records the decision |

Full parameters are at http://localhost:8000/docs while the app runs.
