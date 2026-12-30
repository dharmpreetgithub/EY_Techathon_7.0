"""HTTP layer. Holds no state of its own: every request opens the ledger and reads the case from it."""

import hashlib
import json
import os
import re
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Iterator, Literal

import yaml
from fastapi import Depends, FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import Field, ValidationError

from .ledger import Ledger
from .models import Evidence, Strict, Ticket
from .pack import TaskPack, load_pack
from .photos import MAX_BYTES, BadPhoto, check
from .readers import READERS
from .script import spoken
from .session import Case, CaseClosed
from .voice import MAX_BYTES as MAX_AUDIO, Voice, VoiceError, choose

SAFE_ID = r"^[A-Za-z0-9_-]{1,64}$"
Id = Annotated[str, Field(pattern=SAFE_ID)]


class NewCase(Strict):
    job: Id
    lang: Literal["hi-en", "en"] = "hi-en"


class Utterance(Strict):
    id: Id
    text: Annotated[str, Field(min_length=1, max_length=1000)]
    confidence: Annotated[float, Field(ge=0, le=1)] = 1.0
    via: Literal["typed", "browser", "demo"] = "typed"
    heard: Annotated[str | None, Field(max_length=1000)] = None      # the browser's own words, before any correction


class Skip(Strict):
    claim: Id
    why: Annotated[str, Field(min_length=1, max_length=300)]


class Review(Strict):
    decision: Literal["accept", "return", "take_over"]
    note: Annotated[str, Field(max_length=1000)] = ""
    reviewer: Annotated[str, Field(min_length=1, max_length=80)]


def create_app(root: Path | None = None, data: Path | None = None, reader: str | None = None,
               voice: Voice | None = None) -> FastAPI:
    root = root or Path(os.environ.get("PAKKA_ROOT", Path(__file__).resolve().parents[2]))
    data = data or Path(os.environ.get("PAKKA_DATA", root / "data"))
    photos = data / "photos"
    photos.mkdir(parents=True, exist_ok=True)
    packs = {p.id: p for p in (load_pack(f) for f in sorted((root / "packs").glob("*.yaml")))}
    jobs = {j["id"]: j for j in yaml.safe_load((root / "scenarios/jobs.yaml").read_text(encoding="utf-8"))["jobs"]}
    photo_reader = READERS[reader or os.environ.get("PAKKA_READER", "simulated")]()
    voice = voice or choose(root / "models")
    for first in voice.listeners[:1]:            # a local model takes seconds to open, so start now
        if hasattr(first, "warm"):
            threading.Thread(target=first.warm, daemon=True).start()
    samples = yaml.safe_load((root / "scenarios/demo_speech.yaml").read_text(encoding="utf-8")) if voice.demo else {}
    app = FastAPI(title="Pakka Saboot", version="0.2.0")

    def ledger() -> Iterator[Ledger]:
        led = Ledger(str(data / "ledger.db"))
        try:
            yield led
        finally:
            led.close()

    Led = Annotated[Ledger, Depends(ledger, scope="function")]

    def pack_of(led: Ledger, case_id: str) -> TaskPack:
        opened = next((e for e in led.events(case_id) if e.type == "opened"), None)
        if opened is None or opened.payload["pack"] not in packs:
            raise HTTPException(404, "No such job.")
        return packs[opened.payload["pack"]]

    def load(led: Ledger, case_id: str) -> Case:
        return Case(led, pack_of(led, case_id), case_id)

    @app.exception_handler(CaseClosed)
    async def closed(_, e):
        return JSONResponse({"detail": "This job is with the reviewer and can't be changed."}, 409)

    @app.exception_handler(BadPhoto)
    async def bad_photo(_, e):
        return JSONResponse({"detail": str(e)}, 422)

    @app.exception_handler(VoiceError)
    async def voice_failed(_, e):       # 503 tells the phone to keep the recording and try later
        return JSONResponse({"detail": str(e)}, 503 if e.retry else 422)

    @app.get("/api/health")
    def health():
        return {"ok": True, "photo_reader": photo_reader.name, "listen": voice.listens, "speak": voice.speaks,
                "heard_by": [x.name for x in voice.listeners]}

    @app.get("/api/jobs")
    def list_jobs(led: Led):
        started = set(led.case_ids())
        return [{"id": j["id"], "title": j["title"], "site": j["site"], "pack": packs[j["pack"]].name,
                 "started": j["id"] in started} for j in jobs.values()]

    @app.get("/api/cases")
    def list_cases(led: Led):
        out = []
        for cid in led.case_ids():
            v = load(led, cid).view()
            out.append({"id": cid, "title": v["ticket"]["title"], "phase": v["phase"], "outcome": v["outcome"],
                        "open": len(v["open_items"]), "simulated": v["simulated"], "updated_at": v["updated_at"]})
        return out

    @app.post("/api/cases", status_code=201)
    def open_case(body: NewCase, led: Led):
        job = jobs.get(body.job)
        if job is None:
            raise HTTPException(404, "No such job.")
        if led.events(body.job):
            return load(led, body.job).view()       # opening twice resumes the same case
        assigned = datetime.now(timezone.utc) - timedelta(days=job["assigned_days_ago"])
        ticket = Ticket(id=job["id"], title=job["title"], assigned_at=assigned, fields=job["fields"],
                        lat=job.get("lat"), lon=job.get("lon"))
        case = Case.open(led, packs[job["pack"]], ticket, body.lang)
        case.start()
        return case.view()

    @app.get("/api/cases/{case_id}")
    def get_case(case_id: Id, led: Led):
        return load(led, case_id).view()

    @app.post("/api/cases/{case_id}/utterances")
    def utterance(case_id: Id, body: Utterance, led: Led):
        case = load(led, case_id)
        if not case.has_evidence(body.id):          # a resend after a lost reply is not a second statement
            held = case.held(body.id)               # if the server heard it, the server says what it heard
            reader = held["reader"] if held else "demo" if voice.demo and body.via != "typed" else body.via
            case.say(body.text, body.id, body.confidence, reader, held["text"] if held else body.heard)
        return case.view()

    @app.get("/api/cases/{case_id}/demo-speech")
    def demo_speech(case_id: Id, led: Led) -> list[str]:
        return samples.get(load(led, case_id).pack.id, [])

    @app.post("/api/cases/{case_id}/audio")
    def add_audio(case_id: Id, led: Led, file: Annotated[UploadFile, File()], id: Annotated[str, Form(pattern=SAFE_ID)]):
        """Turns a recording into words and holds them. They become evidence when the worker confirms them."""
        case = load(led, case_id)
        if case.has_evidence(id) or case.held(id):
            return case.view()
        if case.phase() != "open":
            raise CaseClosed(case_id)
        raw = file.file.read(MAX_AUDIO + 1)
        if not raw or len(raw) > MAX_AUDIO:
            raise VoiceError("That recording is empty or too long. Try again.", retry=False)
        words, heard_by = voice.hear(raw, file.content_type or "", case.lang, case.pack.vocabulary())
        if not words:
            raise VoiceError("I could not hear that. Tap Talk and try again, or type.", retry=False)
        case.hold(words[:1000], id, heard_by)
        return case.view()

    @app.post("/api/cases/{case_id}/heard/{evidence_id}/drop")
    def drop_heard(case_id: Id, evidence_id: Id, led: Led):
        case = load(led, case_id)
        case.drop(evidence_id)
        return case.view()

    @app.get("/api/cases/{case_id}/speech")
    def latest_reply_aloud(case_id: Id, led: Led):
        """Speaks the newest reply in the case and nothing else, so it can't be used to voice other text."""
        case = load(led, case_id)
        text = next((m["text"] for m in reversed(case.view()["messages"]) if m["who"] == "copilot"), None)
        if not voice.speakers or not text:
            raise HTTPException(404, "Nothing to say.")
        text = spoken(text, case.lang)
        saved = data / "speech" / f"{hashlib.sha256(f'{case.lang}:{text}'.encode()).hexdigest()}.mp3"
        if not saved.exists():          # the same wording is paid for once
            sound = voice.speak(text, case.lang)
            saved.parent.mkdir(exist_ok=True)
            saved.write_bytes(sound)
        return Response(saved.read_bytes(), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    @app.post("/api/cases/{case_id}/photos")
    def add_photo(case_id: Id, led: Led, file: Annotated[UploadFile, File()], id: Annotated[str, Form(pattern=SAFE_ID)],
                  claim: Annotated[str, Form(pattern=SAFE_ID)], captured_at: Annotated[datetime | None, Form()] = None,
                  tz_offset: Annotated[int, Form(ge=-840, le=840)] = 0,
                  lat: Annotated[float | None, Form(ge=-90, le=90)] = None,
                  lon: Annotated[float | None, Form(ge=-180, le=180)] = None,
                  simulated: Annotated[str | None, Form(max_length=1000)] = None):
        case = load(led, case_id)
        if case.has_evidence(id):
            return case.view()
        if case.phase() != "open":
            raise CaseClosed(case_id)
        try:
            spec = case.pack.claim(claim)
        except KeyError:
            raise HTTPException(422, "This job has no such check.")
        if spec.kind == "expert_only":
            raise HTTPException(422, "Only the reviewer can decide this one.")
        raw = file.file.read(MAX_BYTES + 1)
        found = check(raw, tz_offset)
        if captured_at and captured_at.tzinfo is None:
            raise HTTPException(422, "The capture time needs a time zone.")
        try:
            typed = json.loads(simulated) if simulated else None
            if typed is not None and not isinstance(typed, dict):
                raise TypeError("expected an object")
            obs = photo_reader.read(raw, spec, typed)
        except (json.JSONDecodeError, TypeError, ValidationError):
            raise HTTPException(422, "The simulated reading is not valid.")
        ev = Evidence(id=id, source="photo", sha256=found.sha256, captured_at=captured_at or found.exif_time,
                      lat=lat, lon=lon, issues=found.issues, observations=[obs], reader=photo_reader.name)
        (photos / f"{found.sha256}.{found.ext}").write_bytes(raw)
        case.photo(ev)
        return case.view()

    @app.get("/api/cases/{case_id}/photos/{evidence_id}")
    def get_photo(case_id: Id, evidence_id: Id, led: Led):
        sha = next((e.payload["sha256"] for e in led.events(case_id) if e.type == "evidence"
                    and e.payload["id"] == evidence_id and e.payload["source"] == "photo"), None)
        path = next(photos.glob(f"{sha}.*"), None) if sha and re.fullmatch(r"[0-9a-f]{64}", sha) else None
        if path is None:
            raise HTTPException(404, "No such photo.")
        return FileResponse(path, headers={"X-Content-Type-Options": "nosniff"})

    @app.post("/api/cases/{case_id}/skip")
    def skip(case_id: Id, body: Skip, led: Led):
        case = load(led, case_id)
        try:
            case.skip(body.claim, body.why)
        except KeyError:
            raise HTTPException(422, "This job has no such check.")
        return case.view()

    @app.post("/api/cases/{case_id}/submit")
    def submit(case_id: Id, led: Led):
        case = load(led, case_id)
        case.submit()
        return case.view()

    @app.post("/api/cases/{case_id}/review")
    def review(case_id: Id, body: Review, led: Led):
        case = load(led, case_id)
        if case.phase() != "submitted":
            raise HTTPException(409, "Only a job sent for review can be decided.")
        try:
            case.review(body.decision, body.note, body.reviewer)
        except ValueError as e:
            raise HTTPException(422, "Add a note so the technician knows what to do.") from e
        return case.view()

    dist = root / "frontend" / "dist"
    if dist.exists():
        app.mount("/", StaticFiles(directory=dist, html=True))
    return app
