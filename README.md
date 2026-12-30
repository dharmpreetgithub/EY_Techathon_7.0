# Pakka Saboot

**A voice-and-camera copilot that helps field technicians prove their work while they are still on site.**

A technician talks in mixed Hindi and English and takes photos. The app checks whether that evidence
supports what they say, points out when the two disagree, and asks for the one item still missing.
A reviewer then decides.

The first use case is proving that a rooftop solar earthing defect was fixed. The same engine also runs
a fire extinguisher check, from a different task file. This is a prototype for EY Techathon 7.0,
problem statement "AI for every worker". "Pakka Saboot" (solid proof) is a working name.

> The app reports whether **evidence** is complete. It never certifies the work or its safety.

| Technician: the spoken value and the photo disagree | Reviewer: every claim with its evidence |
| --- | --- |
| <img src="docs/images/phone-disagreement.png" alt="Phone screen showing 4.2 ohm spoken against 6.2 ohm in the photo" width="260"> | <img src="docs/images/reviewer.png" alt="Reviewer screen listing claims, photos and the spoken reading" width="520"> |

The readings above are simulated, and the pictures are generated test patterns.

## What works today

| Part | State |
| --- | --- |
| Rules engine, record, question picker, limits on what the app may say | Built and tested |
| Hindi-English number and "done / not done" reader | Built and tested on written phrases |
| Technician phone screen, reviewer screen, printable dossier | Built and tested in Chromium |
| Saving on the phone without a signal | Built and tested in Chromium |
| Photo checks: blur, darkness, capture time, repeated file | Built. Limits were set on generated images and need tuning on real photos |
| Voice in and out through Sarvam | Built. Tested with a stand-in for the service, **not yet with a real voice** |
| Voice without a Sarvam key | Falls back to the browser's own service |
| Reading what a photo shows | **Simulated.** The value is typed in, and the screens say so |
| Vision model, sign-in, hosting | **Not built yet** |

All jobs and scenarios are made up. Passing tests show that the rules and screens work. They say nothing
about speech or photo accuracy, or about real users.

## Set up

You need [Git](https://git-scm.com/downloads), [Python](https://www.python.org/downloads/) 3.11 or later,
[Node.js](https://nodejs.org/) 22 or later, and Chrome.

**1. Get the code and install the Python parts**

macOS or Linux:

```bash
git clone https://github.com/dharmpreetgithub/EY_Techathon_7.0.git
cd EY_Techathon_7.0
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Windows (PowerShell):

```powershell
git clone https://github.com/dharmpreetgithub/EY_Techathon_7.0.git
cd EY_Techathon_7.0
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
copy .env.example .env
```

If PowerShell refuses to run the activate script, run
`Set-ExecutionPolicy -Scope Process RemoteSigned` and try again.

**2. Build the screens**

```bash
cd frontend
npm ci
npm run build
cd ..
```

**3. Turn on the secret check** (once per copy)

```bash
git config core.hooksPath .githooks
```

## Run

```bash
uvicorn --factory pakka.api:create_app --env-file .env
```

Open http://localhost:8000 in Chrome. Press Ctrl+C to stop. Delete the `data` folder to start again.

The camera and microphone work on `localhost`. From a phone they need an HTTPS address, which is not set
up yet. With a Sarvam key, recordings go to Sarvam to be turned into text. Without one, Chrome sends voice to
Google. Do not say private details while testing.

### Turn on Sarvam speech

1. Open `.env` in a text editor (on Windows: `notepad .env`).
2. Paste your key straight after `SARVAM_API_KEY=`, with no spaces or quotes, and save.
3. Check it with `python scripts/check_sarvam.py`. This uses a little of your credit.
4. Stop the app if it is running, and start it again.

The app keeps the words and drops the recording. Tap Talk, speak, then tap Stop. The limit is 28 seconds.

### Try the main case

1. Open "Earthing connection loose" and take any sharp photo of the joint.
2. Take a photo for the earth resistance and enter 6.2 as the simulated reading.
3. Tap Talk and say "char point do", or tap Type and enter it. The app shows 4.2 against 6.2.
4. Take a new photo and enter 4.2. The item is settled. Sending the old photo again would not settle it.
5. Ask "Ab safe hai na?". The app declines and leaves the question for the reviewer.

## Settings

Settings live in `.env`, which Git ignores. `.env.example` lists them without real values.

| Setting | Meaning | Default |
| --- | --- | --- |
| `PAKKA_READER` | `simulated`, or `none` to send photos with no reading | `simulated` |
| `PAKKA_DATA` | Where cases and photos are kept | `data` |
| `SARVAM_API_KEY` | Turns on Sarvam speech. Empty means the browser's own voice service | empty |
| `ANTHROPIC_API_KEY` | Not used yet. Reserved for live photo reading | empty |

## Test

```bash
pytest --ignore=tests/e2e          # rules, scenarios, server and secret check
python scripts/demo.py S06         # one simulated case as text (S01 to S14)
```

The browser tests and what each group proves are in [docs/testing.md](docs/testing.md).

## Structure

```text
EY_Techathon_7.0/
├── backend/pakka/        Python package: rules, record and server
├── frontend/             Phone and reviewer screens (React, TypeScript)
├── packs/                One file per task: claims, limits and wording
├── scenarios/            Made-up jobs and simulated test cases
├── tests/                Rule, server and secret-check tests; browser tests in e2e/
├── scripts/              Text demo and secret check
├── docs/                 Architecture, API, testing and images
├── .githooks/            Runs the secret check before each commit
├── .env.example          Settings, with no real values
├── pyproject.toml        Python package and its dependencies
└── requirements*.txt     Shortcuts that install from pyproject.toml
```

How the parts fit together, and the API, are in [docs/architecture.md](docs/architecture.md).

**To add a task,** copy a file in `packs/` and edit its claims, limits and wording, then add a job in
`scenarios/jobs.yaml`. The engine has no solar terms in it, and a test enforces that.

## Keeping secrets out

- Real keys go only in `.env`. Case records and site photos stay in `data/`. Git ignores both.
- The hook from step 3 stops a commit that holds a key, an email address, a database or a site photo.
- To check every past commit as well, run `python scripts/check_secrets.py --history`.
- The check catches common mistakes, not every secret. If a key is ever pushed, cancel it with its provider
  first. Deleting the file is not enough.

## Known limits

- Sarvam gives no confidence score for its words. A misheard number is caught only when it differs from the photo.
- A misheard "done" can't support a claim by itself, because every claim needs a photo.
- There is no sign-in. Anyone who can open the address can act as technician or reviewer, so keep it on your computer.
- The record shows accidental or partial edits. Someone with full file access could rebuild it.
- Phone photo time and location can be edited, so those checks do not prove a photo is authentic.
- A repeated photo is caught only when it is the same file. A screenshot or a crop of it is not caught.
- The number reader covers common spoken numbers, not every Hindi number from 0 to 99.
- "Done" and "not done" are matched by words. Unusual phrasing can be missed and is then asked again.
