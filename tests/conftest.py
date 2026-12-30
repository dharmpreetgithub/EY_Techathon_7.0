import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from pakka.ledger import Ledger
from pakka.models import Evidence, Observation, Ticket
from pakka.pack import load_pack
from pakka.session import Case

ROOT = Path(__file__).parent.parent
os.environ["SPEECH_TO_TEXT"] = os.environ["TEXT_TO_SPEECH"] = "browser"     # a test must not open the big local model by accident
ASSIGNED = datetime(2026, 12, 20, 9, tzinfo=timezone.utc)
FIELDS = {"solar_earthing": {"inverter_serial": "GT5K-24071188"}, "fire_extinguisher": {"asset_tag": "FE-140"}}


def ticket(pack_id="solar_earthing", id="T1"):
    return Ticket(id=id, assigned_at=ASSIGNED, title="Earthing connection loose", lat=26.9, lon=75.8, fields=FIELDS[pack_id])


def photo(id, claims, sha=None, at=ASSIGNED + timedelta(days=1), issues=(), lat=26.9, lon=75.8):
    return Evidence(id=id, source="photo", sha256=sha or f"sha-{id}", captured_at=at, issues=list(issues), lat=lat, lon=lon,
                    observations=[Observation(claim_id=c, locator="box:0,0,1,1", **v) for c, v in claims.items()])


@pytest.fixture
def pack():
    return load_pack(ROOT / "packs/solar_earthing.yaml")


@pytest.fixture
def case(pack):
    c = Case.open(Ledger(), pack, ticket())
    c.start()
    return c


def status(case, claim):
    return next(r for r in case.results() if r.claim_id == claim)
