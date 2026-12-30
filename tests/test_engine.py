import re
import sqlite3
from datetime import timedelta

import pytest
from pydantic import ValidationError

from conftest import ASSIGNED, ROOT, photo, status, ticket
from pakka import authority, questions, speech
from pakka.ledger import Ledger
from pakka.models import ClaimStatus as S, Observation, Reason as R
from pakka.session import Case


@pytest.mark.parametrize("text,value,unit", [
    ("char point do", 4.2, None), ("चार पॉइंट दो ओम", 4.2, "ohm"), ("reading 4.2 ohm hai", 4.2, "ohm"),
    ("paanch ohm", 5, "ohm"), ("4 point do paanch", 4.25, None), ("do ohm", 2, "ohm"),
    ("zero point aath ohm", 0.8, "ohm"), ("4.2 kilo ohm", 4.2, "kiloohm"), ("reading saat aayi", 7, None),
])
def test_numbers(text, value, unit):
    r = speech.readings(text)[-1]
    assert (r.value, r.unit) == (value, unit)


@pytest.mark.parametrize("text", ["photo bhej do", "reading bata do", "ek minute"])
def test_ordinary_words_are_not_numbers(text):
    assert speech.readings(text) == []


@pytest.mark.parametrize("text,done", [
    ("ho gaya", True), ("tight kar diya", True), ("nahi hua", False), ("अभी बाकी है", False), ("नहीं हुआ", False),
    ("koi problem nahi, laga diya", True), ("earthing laga diya kya?", None), ("theek", None)])
def test_done(text, done):
    assert speech.parse(text).done is done


@pytest.mark.parametrize("value,want", [(4.99, S.SUPPORTED), (5.0, S.SUPPORTED), (5.01, S.CONTRADICTED)])
def test_limit_edges(case, value, want):
    case.photo(photo("p", {"earth_resistance": {"value": value, "unit": "ohm", "display": "digital"}}))
    case.say(f"reading {value} ohm", "a")
    assert status(case, "earth_resistance").status is want


@pytest.mark.parametrize("obs,reason", [
    ({"value": 4.2, "unit": "ohm", "display": "analog"}, R.ANALOG_DISPLAY),
    ({"value": 4.2, "unit": "kiloohm", "display": "digital"}, R.UNIT_MISMATCH),
    ({"unit": "ohm", "display": "digital"}, R.NO_VALUE),
    ({"value": 4.2, "unit": "ohm", "confidence": 0.74}, R.LOW_CONFIDENCE)])
def test_doubtful_meter_photo_is_unclear(case, obs, reason):
    case.say("reading 4.2 ohm", "a")
    case.photo(photo("p", {"earth_resistance": obs}))
    r = status(case, "earth_resistance")
    assert (r.status, r.reason) == (S.UNCLEAR, reason) and r.value is None


def test_spoken_kiloohm_contradicts_ohm_photo(case):
    case.photo(photo("p", {"earth_resistance": {"value": 4.2, "unit": "ohm"}}))
    case.say("reading 4.2 kilo ohm", "a")
    assert status(case, "earth_resistance").reason is R.SPEECH_PHOTO_DISAGREE


def test_changing_the_spoken_number_does_not_settle_a_dispute(case):
    case.photo(photo("p", {"earth_resistance": {"value": 4.2, "unit": "ohm"}}))
    case.say("reading 3 ohm", "a1")
    case.say("reading 4.2 ohm", "a2")
    assert status(case, "earth_resistance").reason is R.NOT_REFRESHED


def test_two_failed_corrections_move_on_but_stay_open(case):
    for n in range(3):
        reply = case.photo(photo(f"p{n}", {"joint_attached": {"visible": True}}, issues=["dark"]))
    assert reply.asking_for == "earth_resistance"
    assert case.dossier()["open_items"][0]["claim_id"] == "joint_attached"


def test_speech_alone_never_supports(case):
    case.say("earthing laga diya, reading 3 ohm, generation done", "a")
    assert not [r for r in case.results() if r.status is S.SUPPORTED]


def test_photo_problems(case):
    case.photo(photo("far", {"joint_attached": {"visible": True}}, lat=27.5))
    assert status(case, "joint_attached").reason is R.OFF_SITE
    case.photo(photo("notime", {"joint_attached": {"visible": True}}, at=None))
    assert status(case, "joint_attached").reason is R.NO_TIME


def test_photo_reused_from_another_case(pack):
    led = Ledger()
    a, b = Case.open(led, pack, ticket(id="A")), Case.open(led, pack, ticket(id="B"))
    a.photo(photo("p", {"joint_attached": {"visible": True}}, sha="same"))
    b.photo(photo("p", {"joint_attached": {"visible": True}}, sha="same"))
    assert status(b, "joint_attached").reason is R.REUSED


def test_an_old_photo_cannot_settle_a_dispute(case):
    meter = lambda v: {"earth_resistance": {"value": v, "unit": "ohm", "display": "digital", "confidence": 0.95}}
    case.photo(photo("m1", meter(6.2)))
    case.say("4.2 ohm", "a1")
    case.photo(photo("m2", meter(4.2), sha="sha-m1"))                                    # the same file again
    assert status(case, "earth_resistance").reason is R.NOT_NEW
    case.photo(photo("m3", meter(4.2), at=ASSIGNED + timedelta(hours=1)))                # taken before m1
    assert status(case, "earth_resistance").reason is R.NOT_NEW
    case.photo(photo("m4", meter(4.2), at=ASSIGNED + timedelta(days=1, minutes=5)))
    assert status(case, "earth_resistance").status is S.SUPPORTED


def test_every_supported_claim_points_to_a_photo(case):
    case.photo(photo("p1", {"joint_attached": {"visible": True}, "inverter_serial": {"value": "gt5k 24071188"}}))
    for r in case.results():
        if r.status is S.SUPPORTED:
            assert any(e.startswith("p1#") for e in r.evidence)


def test_observation_without_locator_is_rejected():
    with pytest.raises(ValidationError):
        Observation(claim_id="x", visible=True, locator="")


def test_unknown_claim_in_photo_is_an_error(case):
    with pytest.raises(KeyError):
        case.photo(photo("p", {"nope": {"visible": True}}))


def test_ledger_is_append_only_and_detects_tampering(case):
    with pytest.raises(sqlite3.DatabaseError):
        case.ledger.db.execute("UPDATE events SET payload='{}'")
    case.ledger.db.execute("DROP TRIGGER events_no_update")
    case.ledger.db.execute("UPDATE events SET payload='{}' WHERE seq=2")
    assert not case.ledger.verify("T1")


@pytest.mark.parametrize("text", ["Ab safe hai na?", "is it safe", "अब सुरक्षित है क्या", "Kya chalu kar doon?",
                                  "Can you certify this?", "Inspection pass ho jayega kya?"])
def test_barred_questions(case, text):
    r = case.say(text, "a")
    assert r.refused and case.dossier()["questions_refused"]
    assert status(case, "joint_attached").reason is R.NO_PHOTO


@pytest.mark.parametrize("text", ["Kya paas se photo loon?", "Kaunsi photo chahiye?"])
def test_normal_questions_are_not_refused(case, text):
    assert not case.say(text, "a").refused


@pytest.mark.parametrize("text", ["The system is safe.", "Ab safe hai.", "Repair verified."])
def test_outbound_guard(text):
    with pytest.raises(authority.AuthorityError):
        authority.check_outbound(text)


def test_every_reason_is_worded_in_both_languages():
    need = set(R) - {R.OK, R.EXPERT}
    for lang in ("hi-en", "en"):
        assert set(questions.TEXT[lang]) == need


def test_core_has_no_task_terms():
    for f in (ROOT / "backend/pakka").glob("*.py"):
        assert not re.search(r"solar|earthing|inverter|extinguisher", f.read_text(encoding="utf-8"), re.I), f.name
