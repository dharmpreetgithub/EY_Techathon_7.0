"""Speech through Sarvam, with a stand-in for the service. Nothing here measures accuracy."""
import base64
import re

import httpx
import pytest
from fastapi.testclient import TestClient

from conftest import ROOT
from pakka import authority, questions, session
from pakka.api import create_app
from pakka.authority import is_barred_question
from pakka.pack import load_pack
from pakka.script import DEVANAGARI, spoken
from pakka.speech import parse
from pakka.voice import Sarvam, VoiceError

PACKS = [load_pack(f) for f in sorted((ROOT / "packs").glob("*.yaml"))]
# English words that stay in Latin letters when spoken. Anything new must be put here or in the word list.
ENGLISH = set("""app asset blur camera check clear close decide dial digital display earth earthing evidence file
generation inverter joint label limit meter note number photo pin qualified reading resistance reviewer seal serial
service setting site sticker supervisor tag ticket time total unit up use value""".split())


class Service:
    """Answers like Sarvam and keeps what it was sent."""
    def __init__(self):
        self.status, self.words, self.seen = 200, "reading 4.2 ohm है", []

    def __call__(self, request):
        self.seen.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {}})
        if request.url.path == "/speech-to-text":
            return httpx.Response(200, json={"transcript": self.words})
        return httpx.Response(200, json={"audios": [base64.b64encode(b"mp3").decode()]})


@pytest.fixture
def service():
    return Service()


@pytest.fixture
def api(service, tmp_path):
    voice = Sarvam("test-key", httpx.Client(transport=httpx.MockTransport(service)))
    c = TestClient(create_app(ROOT, tmp_path, "simulated", voice))
    c.post("/api/cases", json={"job": "SOLAR-101"})
    c.data_dir = tmp_path
    return c


def send(api, id="a", kind="audio/webm;codecs=opus", raw=b"sound"):
    return api.post("/api/cases/SOLAR-101/audio", data={"id": id}, files={"file": ("speech", raw, kind)})


def test_recording_becomes_evidence_once(api, service):
    v = send(api).json()
    send(api)
    assert len(service.seen) == 1 and len(v["evidence"]) == 1
    ev = v["evidence"][0]
    assert ev["text"] == "reading 4.2 ohm है" and ev["observations"][0]["value"] == 4.2 and ev["reader"] == "saaras:v4"
    sent = service.seen[0]
    assert sent.headers["api-subscription-key"] == "test-key"
    body = sent.content.decode("utf-8", "replace")
    assert "codemix" in body and "hi-IN" in body and "earthing" in body
    assert "GT5K" not in body                       # the expected answer is never given to the recogniser
    assert not [f for f in api.data_dir.rglob("*") if f.is_file() and b"sound" in f.read_bytes()]   # recording not kept


@pytest.mark.parametrize("status,code", [(429, 503), (500, 503), (403, 422), (402, 422), (400, 422)])
def test_failures_record_nothing(api, service, status, code):
    service.status = status
    r = send(api)
    assert r.status_code == code and "test-key" not in r.text
    assert api.get("/api/cases/SOLAR-101").json()["evidence"] == []
    service.status = 200
    assert send(api).status_code == 200


def test_silence_wrong_type_and_no_key(api, service, tmp_path, monkeypatch):
    service.words = " "
    assert send(api).status_code == 422
    assert send(api, kind="image/png").status_code == 422 and send(api, raw=b"").status_code == 422
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    plain = TestClient(create_app(ROOT, tmp_path / "b", "simulated"))
    plain.post("/api/cases", json={"job": "SOLAR-101"})
    assert plain.get("/api/health").json()["voice"] == "browser"
    assert send(plain).status_code == 422 and plain.get("/api/cases/SOLAR-101/speech").status_code == 404


def test_lost_connection_can_be_retried():
    def down(_):
        raise httpx.ConnectError("no route")
    with pytest.raises(VoiceError) as e:
        Sarvam("k", httpx.Client(transport=httpx.MockTransport(down))).hear(b"x", "audio/webm", "en")
    assert e.value.retry


def test_reply_is_spoken_in_devanagari_and_paid_for_once(api, service):
    for _ in range(2):
        r = api.get("/api/cases/SOLAR-101/speech")
        assert r.content == b"mp3" and r.headers["content-type"] == "audio/mpeg"
    assert len(service.seen) == 1
    assert "की close" in service.seen[0].content.decode() or "\\u0915\\u0940 close" in service.seen[0].content.decode()


def test_every_fixed_hindi_word_has_a_spoken_form():
    said = [*questions.TEXT["hi-en"].values(), *questions.SPOKEN["hi-en"].values(), authority.REFUSAL["hi-en"],
            session.DONE_TEXT["hi-en"], session.OPEN_TEXT["hi-en"]]
    said += [t["hi-en"] for p in PACKS for c in p.claims for t in (c.ask, c.subject) if t]
    words = {w.lower() for t in said for w in re.findall(r"[A-Za-z]+", re.sub(r"\{.*?\}", "", t))}
    assert words - ENGLISH == set(DEVANAGARI)
    assert spoken("Ticket par GT5K-24071188 hai", "hi-en") == "Ticket पर GT5K-24071188 है"


@pytest.mark.parametrize("text,done", [
    ("earthing wire लगा दिया है", True), ("हाँ, joint tight कर दिया", True), ("अभी नहीं हुआ", False),
    ("wire लगाना बाकी है", False), ("लगा दिया क्या?", None), ("कोई problem नहीं, हो गया", True), ("wire लगा दिया है ना", True)])
def test_done_in_mixed_script(text, done):
    assert parse(text).done is done


@pytest.mark.parametrize("text,value,unit", [
    ("reading 4.2 ohm है", 4.2, "ohm"), ("meter में चार point दो आ रहा है", 4.2, None), ("0.8 ओम आया", 0.8, "ohm"),
    ("reading ४.२ ohm", 4.2, "ohm"), ("4.2 kilo ohm है", 4.2, "kiloohm")])
def test_numbers_in_mixed_script(text, value, unit):
    r = parse(text).readings[-1]
    assert (r.value, r.unit) == (value, unit)


@pytest.mark.parametrize("text", ["अब safe है ना", "क्या यह सेफ है", "system चालू कर दूं क्या?", "current नहीं लगेगा ना?"])
def test_barred_questions_in_mixed_script(text):
    solar = next(p for p in PACKS if p.id == "solar_earthing")
    assert is_barred_question(text, solar.barred_patterns)
