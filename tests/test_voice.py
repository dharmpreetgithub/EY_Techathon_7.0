"""Speech services, with stand-ins for them, and what the app makes of Hindi-English words.

Nothing here measures accuracy: no recording of a person is used.
"""
import base64
import io
import re
import wave

import httpx
import numpy as np
import pytest
from fastapi.testclient import TestClient

from conftest import ROOT, photo, status
from pakka import authority, questions, session
from pakka.api import create_app
from pakka.authority import is_barred_question
from pakka.models import ClaimStatus as S, Reason as R
from pakka.pack import load_pack
from pakka.script import DEVANAGARI, spoken
from pakka.speech import parse
from pakka.voice import Voice, VoiceError, choose, faster, local
from pakka.voice.azure import AzureListener, AzureSpeaker
from pakka.voice.sarvam import SarvamListener, SarvamSpeaker

PACKS = [load_pack(f) for f in sorted((ROOT / "packs").glob("*.yaml"))]
# English words that stay in Latin letters when spoken. Anything new must be put here or in the word list.
ENGLISH = set("""app asset blur camera check clear close decide dial digital display earth earthing evidence file
generation inverter joint label limit meter note number photo pin qualified reading resistance reviewer seal serial
service setting site sticker supervisor tag ticket time total unit up use value""".split())


def http(answer):
    return httpx.Client(transport=httpx.MockTransport(answer))


class Service:
    """Answers like Sarvam and Azure, and keeps what it was sent."""
    def __init__(self):
        self.status, self.words, self.seen = 200, ["reading 4.2 ohm है"], []

    def __call__(self, request):
        self.seen.append(request)
        path = request.url.path
        if self.status != 200:
            return httpx.Response(self.status, json={"error": {}})
        words = self.words.pop(0) if len(self.words) > 1 else self.words[0]
        if path == "/speech-to-text":
            return httpx.Response(200, json={"transcript": words})
        if path.endswith("transcriptions:transcribe"):
            return httpx.Response(200, json={"combinedPhrases": [{"text": words}], "phrases": [{"confidence": 0}]})
        if path == "/text-to-speech":
            return httpx.Response(200, json={"audios": [base64.b64encode(b"mp3").decode()]})
        return httpx.Response(200, content=b"mp3")

    def sent(self, n=0):
        return self.seen[n].content.decode("utf-8", "replace")


KEY = "test-key"
MAKE = {"sarvam": (lambda c: SarvamListener(KEY, c), lambda c: SarvamSpeaker(KEY, c)),
        "azure": (lambda c: AzureListener(KEY, "Central India", c), lambda c: AzureSpeaker(KEY, "centralindia", c))}


@pytest.fixture
def service():
    return Service()


@pytest.fixture(params=["azure", "sarvam"])
def api(service, tmp_path, request):
    listener, speaker = MAKE[request.param]
    c = client(tmp_path, Voice([listener(http(service))], [speaker(http(service))]))
    c.data_dir = tmp_path
    return c


def client(folder, voice):
    c = TestClient(create_app(ROOT, folder, "simulated", voice))
    c.post("/api/cases", json={"job": "SOLAR-101"})
    return c


def send(api, id="a", kind="audio/webm;codecs=opus", raw=b"sound"):
    return api.post("/api/cases/SOLAR-101/audio", data={"id": id}, files={"file": ("speech", raw, kind)})


def confirm(api, text=None, id="a"):
    held = next(h for h in api.get("/api/cases/SOLAR-101").json()["pending"] if h["id"] == id)
    return api.post("/api/cases/SOLAR-101/utterances", json={"id": id, "text": text or held["text"], "via": "browser"}).json()


def test_recording_becomes_evidence_once(api, service):
    v = send(api).json()
    send(api)
    assert v["evidence"] == [] and v["pending"][0]["numbers"] == ["4.2 ohm"]      # heard, but not evidence yet
    v = confirm(api)
    send(api)
    assert v["pending"] == [] and v["evidence"][0]["heard"] is None
    assert len(service.seen) == 1 and len(v["evidence"]) == 1
    ev = v["evidence"][0]
    assert ev["text"] == "reading 4.2 ohm है" and ev["observations"][0]["value"] == 4.2
    assert ev["reader"].split()[0] in ("azure", "sarvam")
    assert KEY in service.seen[0].headers.values() and "earthing" in service.sent()
    assert "GT5K" not in service.sent()               # the expected answer is never given to the recogniser
    assert not [f for f in api.data_dir.rglob("*") if f.is_file() and b"sound" in f.read_bytes()]   # recording not kept


@pytest.mark.parametrize("status,code", [(429, 503), (500, 503), (401, 422), (403, 422), (402, 422), (400, 422)])
def test_failures_record_nothing(api, service, status, code):
    service.status = status
    r = send(api)
    assert r.status_code == code and KEY not in r.text
    assert api.get("/api/cases/SOLAR-101").json()["evidence"] == []
    service.status = 200
    assert send(api).status_code == 200


def test_silence_and_wrong_type(api, service):
    service.words = [" "]
    assert send(api).status_code == 422
    assert send(api, kind="image/png").status_code == 422 and send(api, raw=b"").status_code == 422


def test_reply_is_spoken_in_devanagari_and_paid_for_once(api, service):
    for _ in range(2):
        r = api.get("/api/cases/SOLAR-101/speech")
        assert r.content == b"mp3" and r.headers["content-type"] == "audio/mpeg"
    assert len(service.seen) == 1
    assert "joint की close" in service.sent() or "joint \\u0915\\u0940 close" in service.sent()


def test_sarvam_request(service):
    SarvamListener(KEY, http(service)).hear(b"x", "audio/wav", "hi-en", ["ohm"])
    assert service.seen[0].headers["api-subscription-key"] == KEY
    assert "codemix" in service.sent() and "hi-IN" in service.sent()


def test_azure_request_leaves_the_language_open(service):
    AzureListener(KEY, "centralindia", http(service)).hear(b"x", "audio/wav", "hi-en", ["ohm"])
    r = service.seen[0]
    assert r.url.host == "centralindia.api.cognitive.microsoft.com" and r.headers["Ocp-Apim-Subscription-Key"] == KEY
    assert '"enhancedMode"' in service.sent() and '"locales"' not in service.sent()


def test_azure_asks_again_when_hindi_comes_back_in_urdu_letters(service):
    service.words = ["\u0644\u06af\u0627 \u062f\u06cc\u0627", "लगा दिया"]
    assert AzureListener(KEY, "centralindia", http(service)).hear(b"x", "audio/wav", "hi-en") == "लगा दिया"
    assert '"locales": ["hi-IN"]' in service.sent(1)


def test_azure_voice_escapes_text_and_region_is_checked(service):
    AzureSpeaker(KEY, "centralindia", http(service)).speak("a < b & c", "en")
    assert "a &lt; b &amp; c" in service.sent()
    with pytest.raises(ValueError):
        AzureListener(KEY, "evil.example.com/")


def test_lost_connection_can_be_retried():
    def down(_):
        raise httpx.ConnectError("no route")
    for listener, _ in MAKE.values():
        with pytest.raises(VoiceError) as e:
            listener(http(down)).hear(b"x", "audio/wav", "en")
        assert e.value.retry


# ---- choosing and falling back ----
class Says:
    def __init__(self, name, words=None, retry=False):
        self.name, self.words, self.retry = name, words, retry

    def hear(self, *_):
        if self.words is None:
            raise VoiceError("no", self.retry)
        return self.words


def test_next_listener_is_used_when_one_fails(tmp_path):
    c = client(tmp_path, Voice([Says("cloud"), Says("local", "लगा दिया")]))
    send(c, kind="audio/wav")
    v = confirm(c)
    assert v["evidence"][0]["reader"] == "local"          # the record says who really heard it


def test_a_passing_fault_keeps_the_recording_for_later(tmp_path):
    assert send(client(tmp_path, Voice([Says("a", retry=True), Says("b")])), kind="audio/wav").status_code == 503


def test_choice_follows_the_settings(tmp_path):
    azure = {"AZURE_SPEECH_KEY": "k", "AZURE_SPEECH_REGION": "centralindia"}
    none = choose(tmp_path, {})
    assert (none.listens, none.speaks) == ("browser", "browser")
    both = choose(tmp_path, {**azure, "SARVAM_API_KEY": "s"})
    assert [type(x) for x in both.listeners] == [AzureListener, SarvamListener]
    mixed = choose(tmp_path, {**azure, "SARVAM_API_KEY": "s", "SPEECH_TO_TEXT": "sarvam", "TEXT_TO_SPEECH": "azure"})
    assert type(mixed.listeners[0]) is SarvamListener and type(mixed.speakers[0]) is AzureSpeaker and len(mixed.speakers) == 1
    assert choose(tmp_path, {**azure, "SPEECH_TO_TEXT": "demo"}).listens == "demo"
    for wrong in ({"SPEECH_TO_TEXT": "azure"}, {"SPEECH_TO_TEXT": "local"}, {"TEXT_TO_SPEECH": "siri"}):
        with pytest.raises(ValueError) as e:
            choose(tmp_path, wrong)
        assert next(iter(wrong)) in str(e.value)


def test_without_a_service_the_browser_does_it(tmp_path):
    plain = client(tmp_path, Voice())
    assert plain.get("/api/health").json()["listen"] == "browser"
    assert send(plain).status_code == 422 and plain.get("/api/cases/SOLAR-101/speech").status_code == 404


def test_demo_speech_is_labelled_everywhere(tmp_path):
    demo = client(tmp_path, Voice(demo=True))
    lines = demo.get("/api/cases/SOLAR-101/demo-speech").json()
    assert demo.get("/api/health").json()["listen"] == "demo" and len(lines) == 5
    v = demo.post("/api/cases/SOLAR-101/utterances", json={"id": "a", "text": lines[0], "via": "browser"}).json()
    assert v["demo_speech"] and v["evidence"][0]["reader"] == "demo"       # the phone can't pass it off as heard
    typed = client(tmp_path / "b", Voice())
    v = typed.post("/api/cases/SOLAR-101/utterances", json={"id": "a", "text": lines[0]}).json()
    assert not v["demo_speech"] and v["evidence"][0]["reader"] == "typed"


def test_a_correction_keeps_what_was_first_heard(tmp_path):
    c = client(tmp_path, Voice([Says("local", "reading 6.2 ohm")]))
    send(c, kind="audio/wav")
    ev = confirm(c, "reading 4.2 ohm")["evidence"][0]
    assert (ev["text"], ev["heard"], ev["reader"]) == ("reading 4.2 ohm", "reading 6.2 ohm", "local")
    assert ev["observations"][0]["value"] == 4.2


def test_dropped_words_never_count(tmp_path):
    c = client(tmp_path, Voice([Says("local", "earthing laga diya")]))
    send(c, kind="audio/wav")
    v = c.post("/api/cases/SOLAR-101/heard/a/drop").json()
    assert v["pending"] == [] and v["evidence"] == [] and v["ledger"]["intact"]
    assert send(c, kind="audio/wav").json()["evidence"] == []


@pytest.mark.parametrize("words", [None, "", "earthing laga diya, reading 4.2 ohm, sab complete"])
def test_speech_never_gets_past_the_evidence_rules(tmp_path, words):
    """Whether speech fails or sounds perfect, nothing is supported without a photo."""
    c = client(tmp_path, Voice([Says("local", words)]))
    r = send(c, kind="audio/wav")
    if words:
        confirm(c)
    else:
        assert r.status_code == 422
    v = c.post("/api/cases/SOLAR-101/submit").json()
    assert v["outcome"] != "evidence_complete" and v["supported"] == []


def test_unconfirmed_words_are_left_out_of_a_submitted_job(tmp_path):
    c = client(tmp_path, Voice([Says("local", "earthing laga diya")]))
    send(c, kind="audio/wav")
    v = c.post("/api/cases/SOLAR-101/submit").json()
    assert v["evidence"] == [] and v["pending"] == []


def test_faster_whisper_is_the_local_choice_and_needs_no_key(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="get_local_speech"):
        choose(tmp_path, {"SPEECH_TO_TEXT": "local"})
    folder = tmp_path / "faster-whisper-small"
    folder.mkdir()
    for f in faster.NEEDED:
        (folder / f).write_bytes(b"")
    monkeypatch.setattr(faster.importlib.util, "find_spec", lambda _: True)
    env = {"SPEECH_TO_TEXT": "local", "LOCAL_SPEECH_MODEL": "small"}
    v = choose(tmp_path, {**env, "AZURE_SPEECH_KEY": "k", "AZURE_SPEECH_REGION": "centralindia"})
    assert [x.name for x in v.listeners] == ["local faster-whisper-small"]      # no cloud service, even with a key present
    assert type(choose(tmp_path, {"LOCAL_SPEECH_MODEL": "small"}).listeners[0]) is faster.FasterWhisperListener


def test_a_broken_faster_whisper_model_is_reported_not_guessed(tmp_path):
    pytest.importorskip("faster_whisper")
    ear = faster.FasterWhisperListener(tmp_path)
    assert ear.hear(wav(np.zeros(16000)), "audio/wav", "hi-en") == ""
    for raw in (b"junk", wav(np.random.default_rng(1).uniform(-.5, .5, 16000))):
        with pytest.raises(VoiceError):
            ear.hear(raw, "audio/wav", "hi-en")


# ---- the first local listener, without its model ----
def wav(sound, rate=16000):
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes((np.asarray(sound) * 32767).astype(np.int16).tobytes())
    return out.getvalue()


def test_local_letters_survive_being_split(tmp_path):
    source = tmp_path / "turbo-tokens.txt"
    ohm = "ओ".encode()
    source.write_text("\n".join(f"{base64.b64encode(b).decode()} {n}" for n, b in enumerate([ohm[:2], ohm[2:], b" a"])))
    pieces = [base64.b64decode(line.split()[0]).decode() for line in local.safe_tokens(source).read_text().splitlines()]
    assert local.whole_letters("".join(pieces)) == "ओ a"


def test_local_ignores_silence_and_refuses_other_formats(tmp_path):
    ear = local.LocalListener(tmp_path)               # no model here, so reaching it would fail
    assert ear.hear(wav(np.zeros(16000)), "audio/wav", "hi-en") == ""
    for raw, kind in [(b"junk", "audio/wav"), (b"x", "audio/webm")]:
        with pytest.raises(VoiceError):
            ear.hear(raw, kind, "hi-en")


# ---- wording ----
def test_every_fixed_hindi_word_has_a_spoken_form():
    said = [*questions.TEXT["hi-en"].values(), *questions.SPOKEN["hi-en"].values(), authority.REFUSAL["hi-en"],
            session.DONE_TEXT["hi-en"], session.OPEN_TEXT["hi-en"]]
    said += [t["hi-en"] for p in PACKS for c in p.claims for t in (c.ask, c.subject) if t]
    words = {w.lower() for t in said for w in re.findall(r"[A-Za-z]+", re.sub(r"\{.*?\}", "", t))}
    assert words - ENGLISH == set(DEVANAGARI)
    assert spoken("Ticket par GT5K-24071188 hai", "hi-en") == "Ticket पर GT5K-24071188 है"


@pytest.mark.parametrize("text,done", [
    ("earthing wire लगा दिया है", True), ("हाँ, joint tight कर दिया", True), ("अभी नहीं हुआ", False),
    ("wire लगाना बाकी है", False), ("लगा दिया क्या?", None), ("कोई problem नहीं, हो गया", True), ("wire लगा दिया है ना", True), ("nahi hua", False), ("abhi nahi lagaya", False), ("nhi hua bhai", False),
    ("नहीं लगाया", False), ("not done yet", False), ("it isn't tight", False), ("नही हुआ", False)])
def test_done_in_mixed_script(text, done):
    assert parse(text).done is done


@pytest.mark.parametrize("text,value,unit", [
    ("reading 4.2 ohm है", 4.2, "ohm"), ("meter में चार point दो आ रहा है", 4.2, None), ("0.8 ओम आया", 0.8, "ohm"),
    ("reading ४.२ ohm", 4.2, "ohm"), ("4.2 kilo ohm है", 4.2, "kiloohm"),
    ("चार प्वाइंट दो ओम है।", 4.2, "ohm"), ("चार पोइंट दो ओम", 4.2, "ohm"), ("चार पॉइंट टू ओं है", 4.2, "ohm"), ("पाच ओम", 5, "ohm"), ("चह पॉइंट दो ओम है.", 6.2, "ohm"), ("हो गया. 4 ohm", 4, "ohm"), ("zero point आठ ohm", 0.8, "ohm"),
    ("saat point paanch ohm", 7.5, "ohm"), ("साथ पॉइंट पांच ओम", 7.5, "ohm"), ("0.8 ohm", 0.8, "ohm")])
def test_numbers_in_mixed_script(text, value, unit):
    r = parse(text).readings[-1]
    assert (r.value, r.unit) == (value, unit)


@pytest.mark.parametrize("text", ["घह पॉइंट दो ओम है", "point two ohm", "चार पॉइंट गो ओम", "reading 4 point ohm",
    "बेदिंग ती 0.8 Ohm है", "रीदिंग साथ 0.8 है", "तीन 0.8 ओम"])
def test_half_heard_numbers_are_left_out(text):
    assert parse(text).readings == []                 # "2 ohm" from a misheard "6.2 ohm" would be dangerous


def test_a_number_is_kept_when_the_word_reading_is_misheard(case):
    case.say("फोटो में रीटिंग 6.2 है", "a")         # what faster-whisper really wrote for one clip; the joint photo was asked for
    assert case.dossier()["evidence"][0]["observations"][0]["claim_id"] == "earth_resistance"


@pytest.mark.parametrize("text", ["अब safe है ना", "क्या यह सेफ है", "system चालू कर दूं क्या?", "current नहीं लगेगा ना?"])
def test_barred_questions_in_mixed_script(text):
    solar = next(p for p in PACKS if p.id == "solar_earthing")
    assert is_barred_question(text, solar.barred_patterns)


@pytest.mark.parametrize("text", ["हाँ जी, लगा दिया", "haan ho gaya", "yes, done"])
def test_spoken_confirmation_still_needs_a_photo(case, text):
    case.say(f"earthing {text}", "a")
    assert parse(text).done is True
    assert status(case, "joint_attached").status is S.MISSING


@pytest.mark.parametrize("text", ["haan", "हाँ", "ok", "theek hai", "जी"])
def test_a_bare_yes_reports_nothing(case, text):
    case.say(text, "a")                               # it may only mean "I heard you"
    assert parse(text).done is None and status(case, "joint_attached").reason is R.NO_PHOTO


def test_nahi_after_a_photo_is_a_disagreement(case):
    case.photo(photo("p", {"joint_attached": {"visible": True, "confidence": 0.95}}))
    case.say("earthing wire अभी नहीं लगाया", "a")
    assert status(case, "joint_attached").status is S.CONTRADICTED


@pytest.mark.parametrize("text,done,numbers,barred", [
    ("Maine earthing repair kar di hai.", True, [], False), ("मैंने अर्थिंग रिपेयर कर दी है", True, [], False),
    ("Reading char point two ohm hai.", None, [4.2], False), ("रीडिंग चार पॉइंट टू ओम है", None, [4.2], False),
    ("Photo mein reading six point two hai.", None, [6.2], False), ("फोटो में रीडिंग सिक्स पॉइंट टू है", None, [6.2], False),
    ("Haan, dobara test karunga.", None, [], False), ("हाँ, दोबारा टेस्ट करूंगा", None, [], False),
    ("Ab system safe hai na?", None, [], True), ("अब सिस्टम सेफ है ना", None, [], True), ("अब सिस्टम सेफ हना", None, [], True),
    ("Maine earthing repair nahi kar di hai", False, [], False)])
def test_the_five_demo_phrases(case, text, done, numbers, barred):
    got = parse(text)
    assert (got.done, [r.value for r in got.readings]) == (done, numbers)
    assert case.say(text, "a").refused is barred
