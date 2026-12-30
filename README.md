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
| Voice through Azure AI Speech (or Sarvam) | Built. Tested with stand-ins, **not yet with the live service** |
| Listening on this computer with faster-whisper, free, no account | Built. Run for real on computer-made voices, **not yet on a person's voice** |
| Confirming or correcting what was heard | Built. Words count only after the technician agrees, and a correction keeps the first version |
| Demo speech | Built. Sample sentences to pick from, labelled as demo on every screen |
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
up yet. A cloud speech service receives your recordings if you set one up. With no speech set up, Chrome sends voice
to Google. The on-computer option sends nothing. The app keeps the words and drops the recording. Do not say private details while testing.

### Turn on speech

With nothing set up, the browser listens and speaks. Restart the app after a change.

#### Free speech on this computer (recommended for the demo)

Nothing is paid for, no key is needed, and the sound stays on your computer. It needs about 1.6 GB of disk, 2.2 GB of
free memory while it runs, and a 64-bit Python from 3.11 to 3.13. The browser speaks the replies.

Windows (PowerShell), in the project folder:

```powershell
.venv\Scripts\Activate.ps1
pip install -e ".[local-speech]"
python scripts/get_local_speech.py
python scripts/check_speech.py --record
```

On macOS or Linux, use `source .venv/bin/activate` for the first line. The rest is the same.

- The third line downloads the model once, checks it, and sets `.env` to use it. If the download stops, run it again.
  Any keys in `.env` stay as they are.
- The fourth line asks you to read five phrases into the microphone and says how the app understood each one.
- If Windows reports a missing DLL, install the
  [Microsoft Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist) (x64).
- If the microphone is blocked, open Windows Settings, then Privacy & security, then Microphone, and allow desktop apps.

Then start the app. Tap Talk, speak, and tap Stop. After a few seconds the app shows what it heard. Tap **Yes, send**,
fix the words, or tap **Say it again**.

#### Azure AI Speech (optional)

1. In the [Azure portal](https://portal.azure.com), create a **Speech** resource in the region **Central India**.
2. Open **Keys and Endpoint** on that resource, and copy Key 1.
3. In `.env`, put the key after `AZURE_SPEECH_KEY=` and `centralindia` after `AZURE_SPEECH_REGION=`, with no spaces or
   quotes. Set `SPEECH_TO_TEXT=azure,local` to fall back to this computer.

#### Demo mode

Set `SPEECH_TO_TEXT=demo`. Talk then offers sample sentences and hears nothing. The phone, the reviewer screen and the
dossier all say so.

How the services compare, and every speech result so far, is in [docs/speech-providers.md](docs/speech-providers.md).

### Try the main case

1. Open "Earthing connection loose" and take any sharp photo of the joint.
2. Take a photo for the earth resistance and enter 6.2 as the simulated reading.
3. Tap Talk, say "reading char point do ohm hai" and tap Yes, send. Or tap Type and enter it. The app shows 4.2 against 6.2.
4. Take a new photo and enter 4.2. The item is settled. Sending the old photo again would not settle it.
5. Ask "Ab safe hai na?". The app declines and leaves the question for the reviewer.

## Settings

Settings live in `.env`, which Git ignores. `.env.example` lists them without real values.

| Setting | Meaning | Default |
| --- | --- | --- |
| `PAKKA_READER` | `simulated`, or `none` to send photos with no reading | `simulated` |
| `PAKKA_DATA` | Where cases and photos are kept | `data` |
| `SPEECH_TO_TEXT` | `local`, `auto`, `browser`, `demo`, or a list such as `azure,local`, tried in order | `auto` |
| `LOCAL_SPEECH_MODEL` | `turbo` or `small`. Small is much worse at Hindi numbers | `turbo` |
| `TEXT_TO_SPEECH` | `auto`, `browser`, or a list such as `azure` | `auto` |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Turn on Azure speech | empty |
| `SARVAM_API_KEY` | Turns on Sarvam speech | empty |
| `ANTHROPIC_API_KEY` | Not used yet. Reserved for live photo reading | empty |

## Test

```bash
pytest --ignore=tests/e2e          # rules, scenarios, server and secret check
python scripts/demo.py S06         # one simulated case as text (S01 to S14)
python scripts/check_speech.py --record                # your voice, five phrases
python scripts/check_speech.py my-recording.wav        # your own WAV, MP3, OGG or WEBM file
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
├── scripts/              Text demo, speech set-up and check, secret check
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

- Real keys go only in `.env`. Case records and site photos stay in `data/`. Git ignores both, and the speech model in `models/`.
- The hook from step 3 stops a commit that holds a key, an email address, a database or a site photo.
- To check every past commit as well, run `python scripts/check_secrets.py --history`.
- The check catches common mistakes, not every secret. If a key is ever pushed, cancel it with its provider
  first. Deleting the file is not enough.

## Known limits

- The speech services used give no usable confidence score. A misheard number is caught only when it differs from the photo.
- On this computer, a phrase took 4 to 5 seconds on a 4-core test machine. A slower laptop will take longer.
- Local speech sometimes misspells words, mostly "reading" and "repair". The number is what matters, so check it before you send.
- A misheard "done" can't support a claim by itself, because every claim needs a photo.
- There is no sign-in. Anyone who can open the address can act as technician or reviewer, so keep it on your computer.
- The record shows accidental or partial edits. Someone with full file access could rebuild it.
- Phone photo time and location can be edited, so those checks do not prove a photo is authentic.
- A repeated photo is caught only when it is the same file. A screenshot or a crop of it is not caught.
- The number reader covers common spoken numbers, not every Hindi number from 0 to 99.
- "Done" and "not done" are matched by words. Unusual phrasing can be missed and is then asked again.
