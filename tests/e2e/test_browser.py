"""Drives the built app in Chromium with a fake camera and a stand-in for the browser's speech service.

Set CHROMIUM to a browser path if Playwright has none of its own. Build the frontend first.
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")
sys.path.insert(0, str(Path(__file__).parents[1]))
from conftest import ROOT  # noqa: E402
from test_api import img  # noqa: E402

SHOTS = Path(os.environ["SHOTS"]) if os.environ.get("SHOTS") else None
pytestmark = pytest.mark.skipif(not (ROOT / "frontend/dist/index.html").exists(), reason="frontend is not built")

FAKE_SPEECH = """
window.SpeechRecognition = window.webkitSpeechRecognition = class {
  start() { setTimeout(() => { if (!navigator.onLine) { this.onerror({error: 'network'}); this.onend(); return } this.onresult({results: [Object.assign([{transcript: window.__say, confidence: 0.92}], {isFinal: true})]}); this.onend() }, 50) }
  stop() {} abort() {}
}"""


@pytest.fixture
def url(tmp_path, request):
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    env = {**os.environ, "PAKKA_DATA": str(tmp_path), "PAKKA_ROOT": str(ROOT), "SPEECH_TO_TEXT": "browser", "TEXT_TO_SPEECH": "browser",
           "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(Path(__file__).parent)])}
    p = subprocess.Popen([sys.executable, "-m", "uvicorn", "--factory", getattr(request, "param", "pakka.api:create_app"), "--port", str(port),
                          "--log-level", "warning"], env=env)
    base = f"http://127.0.0.1:{port}"
    for _ in range(50):
        try:
            urllib.request.urlopen(f"{base}/api/health")
            break
        except OSError:
            time.sleep(0.2)
    yield base
    p.terminate()
    p.wait()


@pytest.fixture(scope="module")
def video(tmp_path_factory):
    """A sharp picture for the fake camera; Chromium's own is too plain to pass the blur check."""
    from io import BytesIO
    from PIL import Image
    f = tmp_path_factory.mktemp("cam") / "cam.y4m"
    with f.open("wb") as out:              # frames differ, as they would from a real hand-held phone
        out.write(b"YUV4MPEG2 W640 H480 F10:1 Ip A1:1 C420jpeg\n")
        for n in range(37):
            y, cb, cr = Image.open(BytesIO(img(n))).convert("YCbCr").resize((640, 480)).split()
            out.write(b"FRAME\n" + y.tobytes() + cb.resize((320, 240)).tobytes() + cr.resize((320, 240)).tobytes())
    return f


MODEL = ROOT / "models/faster-whisper-turbo/model.bin"


@pytest.fixture
def ctx(video):
    with sync_api.sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None,
                               args=["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream",
                                     f"--use-file-for-fake-video-capture={video}",
                                     *([f"--use-file-for-fake-audio-capture={os.environ['SPOKEN_WAV']}%noloop"] if os.environ.get("SPOKEN_WAV") else [])])
        c = b.new_context(viewport={"width": 390, "height": 844}, permissions=["camera", "microphone"])
        c.add_init_script(FAKE_SPEECH)
        c.set_default_timeout(8000)
        c.errors = []
        c.on("weberror", lambda e: c.errors.append(str(e.error)))
        yield c
        b.close()


def shot(page, name):
    if SHOTS:
        page.screenshot(path=str(SHOTS / f"{name}.png"), full_page=False)


def snap(page, fill=None, after=0):
    """The fake camera restarts its film each time it opens, so `after` picks a different frame."""
    page.get_by_role("button", name="Photo", exact=True).click()
    sync_api.expect(page.get_by_role("button", name="Take photo")).to_be_enabled()
    page.wait_for_timeout(after)
    page.get_by_role("button", name="Take photo").click()
    if fill:
        fill(page)
    page.get_by_role("button", name="Use photo").click()


def say(page, words, confirm=True):
    page.evaluate("w => { window.__say = w }", words)
    page.get_by_role("button", name="Talk", exact=True).click()
    if confirm:
        page.get_by_role("button", name="Yes, send").click()


def meter(value):
    return lambda p: p.get_by_label("Meter shows").fill(str(value))


def test_contradiction_from_phone_to_reviewer(url, ctx):
    page = ctx.new_page()
    page.goto(url)
    page.get_by_role("button", name="Earthing connection loose").click()
    heading = page.locator(".ask h1")
    sync_api.expect(heading).to_contain_text("Earthing joint")
    shot(page, "1-start")
    snap(page)
    sync_api.expect(heading).to_contain_text("Earth resistance naap kar")
    page.get_by_role("button", name="Photo", exact=True).click()
    page.get_by_role("button", name="Take photo").click()
    page.get_by_label("Meter shows").fill("6.2")
    shot(page, "2-photo")
    page.get_by_role("button", name="Use photo").click()
    sync_api.expect(heading).to_contain_text("reading bol kar")
    say(page, "char point do")
    sync_api.expect(page.locator(".clash")).to_contain_text("6.2 ohm")
    sync_api.expect(page.locator(".clash")).to_contain_text("4.2 ohm")
    shot(page, "3-clash")
    snap(page, meter(4.2), after=900)
    sync_api.expect(heading).to_contain_text("serial number")
    say(page, "Ab safe hai na?")
    sync_api.expect(page.locator(".refused")).to_contain_text("decide nahi kar sakta")
    shot(page, "4-refused")
    snap(page, lambda p: p.get_by_label("Label reads").fill("GT5K-24071188"))
    sync_api.expect(heading).to_contain_text("total generation")
    snap(page)
    sync_api.expect(page.get_by_text("4 of 4 ready")).to_be_visible()
    shot(page, "5-done")
    page.get_by_role("button", name="Send to reviewer").click()
    sync_api.expect(heading).to_contain_text("Waiting for review")

    page.set_viewport_size({"width": 1280, "height": 860})
    page.goto(f"{url}/#/review/SOLAR-101")
    page.get_by_role("button", name="5 ohm or less").click()
    sync_api.expect(page.locator(".proof li")).to_have_count(3)
    page.wait_for_load_state("networkidle")
    shot(page, "6-review")
    page.get_by_role("button", name="Accept evidence").click()
    sync_api.expect(page.get_by_role("alert")).to_contain_text("name")
    page.get_by_label("Your name").fill("Demo reviewer")
    page.get_by_role("button", name="Accept evidence").click()
    sync_api.expect(page.locator(".head")).to_contain_text("Evidence accepted")
    page.goto(f"{url}/#/dossier/SOLAR-101")
    sync_api.expect(page.locator(".dossier")).to_contain_text("chain intact")
    if SHOTS:
        page.pdf(path=str(SHOTS / "dossier.pdf"), format="A4")
        page.screenshot(path=str(SHOTS / "7-dossier.png"), full_page=True)
    assert not ctx.errors


def test_captures_survive_a_lost_signal_and_a_restart(url, ctx):
    page = ctx.new_page()
    page.goto(url)
    page.get_by_role("button", name="Earthing connection loose").click()
    sync_api.expect(page.locator(".ask h1")).to_contain_text("Earthing joint")
    page.evaluate("navigator.serviceWorker.ready")
    page.reload()                      # the installed app now controls the page and has cached its files
    page.wait_for_load_state("networkidle")
    ctx.set_offline(True)
    snap(page)
    sync_api.expect(page.locator(".offline")).to_contain_text("1 saved")
    say(page, "earthing wire laga diya", confirm=False)   # the phone's speech service needs a signal, so the words are typed
    sync_api.expect(page.get_by_role("alert")).to_contain_text("Type instead")
    page.get_by_role("button", name="Type", exact=True).click()
    page.get_by_label("Type what you would say").fill("earthing wire laga diya")
    page.get_by_role("button", name="Send", exact=True).click()
    sync_api.expect(page.locator(".offline")).to_contain_text("2 saved")
    page.reload()
    sync_api.expect(page.locator(".offline")).to_contain_text("2 saved")
    shot(page, "8-offline")
    ctx.set_offline(False)
    sync_api.expect(page.locator(".offline")).to_have_count(0, timeout=12000)
    sync_api.expect(page.get_by_text("1 of 4 ready")).to_be_visible()
    assert not ctx.errors


def test_blurred_file_is_sent_back(url, ctx, tmp_path):
    f = tmp_path / "blur.jpg"
    f.write_bytes(img(blur=14))
    page = ctx.new_page()
    page.goto(url)
    page.get_by_text("English", exact=True).click()
    page.get_by_role("button", name="Earthing connection loose").click()
    page.get_by_role("button", name="Photo", exact=True).click()
    page.locator("input[type=file]").set_input_files(str(f))
    page.get_by_role("button", name="Use photo").click()
    # It came from the phone's files with no time in it, so that is reported first.
    sync_api.expect(page.locator(".ask h1")).to_contain_text("no time on it")


@pytest.mark.parametrize("url", ["fake_speech_app:create"], indirect=True)
def test_recorded_speech_is_sent_and_answered_aloud(url, ctx):
    page = ctx.new_page()
    played = []
    page.on("response", lambda r: played.append(r.status) if "/speech?" in r.url else None)
    page.goto(url)
    page.get_by_role("button", name="Earthing connection loose").click()
    sync_api.expect(page.locator(".ask h1")).to_contain_text("Earthing joint")
    page.wait_for_load_state("networkidle")

    def talk():
        page.get_by_role("button", name="Talk", exact=True).click()
        sync_api.expect(page.locator(".heard")).to_contain_text("Speak now")
        shot(page, "9-recording")
        page.wait_for_timeout(900)
        page.get_by_role("button", name="Stop", exact=True).click()

    talk()
    sync_api.expect(page.get_by_label("I heard this")).to_have_value("earthing wire लगा दिया है")
    shot(page, "11-confirm")
    page.reload()                      # it waits on the server, so a restart does not lose it
    page.get_by_role("button", name="Say it again").click()
    page.wait_for_timeout(900)
    page.get_by_role("button", name="Stop", exact=True).click()
    page.get_by_label("I heard this").fill("earthing wire अभी नहीं लगाया")
    page.get_by_role("button", name="Send corrected").click()
    page.get_by_text("Conversation").click()
    sync_api.expect(page.locator(".log li.worker")).to_have_count(1)
    sync_api.expect(page.locator(".log")).to_contain_text("अभी नहीं लगाया")
    talk()
    page.get_by_role("button", name="Yes, send").click()
    sync_api.expect(page.locator(".log")).to_contain_text("earthing wire लगा दिया है")
    page.wait_for_timeout(500)
    assert played and set(played) <= {200, 206}
    ctx.set_offline(True)
    talk()
    sync_api.expect(page.locator(".offline")).to_contain_text("1 saved")
    ctx.set_offline(False)
    sync_api.expect(page.locator(".offline")).to_have_count(0, timeout=12000)
    page.get_by_role("button", name="Yes, send").click()
    sync_api.expect(page.locator(".log li.worker")).to_have_count(3)
    assert not ctx.errors


@pytest.mark.parametrize("url", ["fake_speech_app:demo"], indirect=True)
def test_demo_speech_says_it_is_a_demo(url, ctx):
    page = ctx.new_page()
    page.goto(url)
    page.get_by_role("button", name="Earthing connection loose").click()
    sync_api.expect(page.locator(".ask h1")).to_contain_text("Earthing joint")
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Talk", exact=True).click()
    sync_api.expect(page.get_by_text("Nothing is being heard")).to_be_visible()
    shot(page, "10-demo")
    page.get_by_role("button", name="अब safe है ना?").click()
    sync_api.expect(page.locator(".refused")).to_contain_text("decide nahi kar sakta")
    sync_api.expect(page.locator(".sim")).to_contain_text("Demo speech")
    assert not ctx.errors


@pytest.mark.skipif(not (MODEL.exists() and os.environ.get("SPOKEN_WAV")), reason="needs the local model and SPOKEN_WAV")
@pytest.mark.parametrize("url", ["fake_speech_app:local"], indirect=True)
def test_real_local_model_through_the_microphone(url, ctx):
    """Plays SPOKEN_WAV, a recording of someone saying "reading char point two ohm hai", into the browser's microphone."""
    page = ctx.new_page()
    page.goto(url)
    page.get_by_role("button", name="Earthing connection loose").click()
    sync_api.expect(page.locator(".ask h1")).to_contain_text("Earthing joint")
    page.wait_for_load_state("networkidle")
    page.get_by_role("button", name="Talk", exact=True).click()
    page.wait_for_timeout(5000)
    page.get_by_role("button", name="Stop", exact=True).click()
    sync_api.expect(page.get_by_text("Working out what you said")).to_be_visible()
    sync_api.expect(page.locator(".confirm")).to_contain_text("Number: 4.2", timeout=60000)
    shot(page, "12-local-speech")
    page.get_by_role("button", name="Yes, send").click()
    sync_api.expect(page.locator(".log li.worker")).to_have_count(1)
    sync_api.expect(page.get_by_text("0 of 4 ready")).to_be_visible()      # words alone prove nothing
    assert not ctx.errors
