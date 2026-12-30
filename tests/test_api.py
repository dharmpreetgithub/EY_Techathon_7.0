import io
import json
from datetime import datetime, timedelta, timezone

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter

from conftest import ROOT
from pakka.api import create_app

NOW = lambda: datetime.now(timezone.utc).isoformat()  # noqa: E731


def img(seed=1, blur=0, dark=False, exif_at=None):
    a = np.random.default_rng(seed).integers(0, 255, (60, 80, 3), dtype=np.uint8)
    im = Image.fromarray(a).resize((800, 600), Image.NEAREST)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    if dark:
        im = im.point(lambda v: v // 10)
    out, ex = io.BytesIO(), Image.Exif()
    if exif_at:
        ex.get_ifd(0x8769)[0x9003] = exif_at
    im.save(out, "JPEG", exif=ex)
    return out.getvalue()


@pytest.fixture
def api(tmp_path):
    return TestClient(create_app(ROOT, tmp_path, "simulated"))


@pytest.fixture
def job(api):
    assert api.post("/api/cases", json={"job": "SOLAR-101"}).status_code == 201
    return "/api/cases/SOLAR-101"


def send(api, job, id, claim, sim=None, data=None, at=True, **form):
    form = {"id": id, "claim": claim, **form}
    if at:
        form["captured_at"] = NOW()
    if sim is not None:
        form["simulated"] = json.dumps(sim)
    return api.post(f"{job}/photos", data=form, files={"file": ("x.jpg", data or img(int.from_bytes(id.encode(), 'big')), "image/jpeg")})


def claim(view, id):
    return next(c for c in view["claims"] if c["claim_id"] == id)


def test_whole_job(api, job):
    v = send(api, job, "p1", "joint_attached", {"visible": True}).json()
    assert v["ask"]["claim"] == "earth_resistance"
    send(api, job, "p2", "earth_resistance", {"value": 6.2, "unit": "ohm", "display": "digital"})
    v = api.post(f"{job}/utterances", json={"id": "a1", "text": "char point do"}).json()
    assert v["ask"]["reason"] == "speech_photo_disagree" and "6.2" in v["ask"]["text"]
    send(api, job, "p3", "earth_resistance", {"value": 4.2, "unit": "ohm", "display": "digital"})
    send(api, job, "p4", "inverter_serial", {"value": "GT5K-24071188"})
    v = send(api, job, "p5", "generation_shown", {"visible": True}).json()
    assert v["outcome"] == "evidence_complete" and v["ask"] is None and v["simulated"]
    assert v["past_disagreements"]
    assert api.get(f"{job}/photos/p1").headers["content-type"] == "image/jpeg"
    assert api.post(f"{job}/submit").json()["phase"] == "submitted"
    assert api.post(f"{job}/utterances", json={"id": "a9", "text": "ho gaya"}).status_code == 409
    r = {"decision": "return", "note": "", "reviewer": "R"}
    assert api.post(f"{job}/review", json=r).status_code == 422
    v = api.post(f"{job}/review", json={**r, "note": "Joint photo from the other side"}).json()
    assert v["phase"] == "open" and v["reviews"][0]["note"]
    api.post(f"{job}/submit")
    assert api.post(f"{job}/review", json={**r, "decision": "accept"}).json()["phase"] == "accepted"
    assert api.get(job).json()["ledger"]["intact"]


@pytest.mark.parametrize("kw,reason", [({"blur": 14}, "blurred"), ({"dark": True}, "dark")])
def test_real_image_checks(api, job, kw, reason):
    v = send(api, job, "p", "joint_attached", {"visible": True}, img(**kw)).json()
    assert claim(v, "joint_attached")["reason"] == reason


def test_time_comes_from_the_file_when_not_taken_in_the_app(api, job):
    v = send(api, job, "p", "joint_attached", {"visible": True}, img(2), at=False).json()
    assert claim(v, "joint_attached")["reason"] == "no_time"
    v = send(api, job, "q", "joint_attached", {"visible": True}, img(3, exif_at="2020:01:01 10:00:00"), at=False).json()
    assert claim(v, "joint_attached")["reason"] == "stale"
    ist = (datetime.now(timezone.utc) + timedelta(minutes=330)).strftime("%Y:%m:%d %H:%M:%S")
    v = send(api, job, "r", "joint_attached", {"visible": True}, img(4, exif_at=ist), at=False, tz_offset=330).json()
    assert claim(v, "joint_attached")["status"] == "supported"
    taken = datetime.fromisoformat(v["evidence"][-1]["captured_at"])
    assert abs(datetime.now(timezone.utc) - taken) < timedelta(minutes=1)


def test_resending_is_harmless(api, job):
    for _ in range(2):
        a = send(api, job, "p", "joint_attached", {"visible": True}).json()
        b = api.post(f"{job}/utterances", json={"id": "a", "text": "safe hai na?"}).json()
    assert len(b["evidence"]) == 1 and len(b["questions_refused"]) == 1 and a["ask"] == b["ask"]


def test_opening_twice_resumes(api, job):
    send(api, job, "p", "joint_attached", {"visible": True})
    assert claim(api.post("/api/cases", json={"job": "SOLAR-101"}).json(), "joint_attached")["status"] == "supported"


def test_reading_a_case_does_not_change_it(api, job):
    before = api.get(job).json()["ledger"]
    assert api.get(job).json()["ledger"] == before


def test_without_a_reader_a_photo_is_never_accepted(tmp_path):
    api = TestClient(create_app(ROOT, tmp_path, "none"))
    api.post("/api/cases", json={"job": "SOLAR-101"})
    v = send(api, "/api/cases/SOLAR-101", "p", "joint_attached", {"visible": True}).json()
    assert claim(v, "joint_attached")["reason"] == "low_confidence" and not v["simulated"]


def test_bad_requests(api, job):
    assert send(api, job, "p", "joint_attached", data=b"not a photo").status_code == 422
    assert send(api, job, "p", "nope").status_code == 422
    assert send(api, job, "p", "system_safe").status_code == 422
    assert send(api, job, "../x", "joint_attached").status_code == 422
    assert send(api, job, "p", "joint_attached", ["x"]).status_code == 422
    assert api.post(f"{job}/utterances", json={"id": "a", "text": ""}).status_code == 422
    assert api.get("/api/cases/none").status_code == 404
    assert api.post("/api/cases", json={"job": "none"}).status_code == 404
