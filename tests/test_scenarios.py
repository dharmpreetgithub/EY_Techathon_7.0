from datetime import timedelta

import pytest
import yaml

from conftest import ASSIGNED, ROOT, photo, ticket
from pakka.ledger import Ledger
from pakka.pack import load_pack
from pakka.session import Case

DATA = yaml.safe_load((ROOT / "scenarios/scenarios.yaml").read_text(encoding="utf-8"))
assert DATA["simulated"] is True


@pytest.mark.parametrize("sc", DATA["scenarios"], ids=lambda s: s["id"])
def test_scenario(sc, tmp_path):
    db, pack = str(tmp_path / "case.db"), load_pack(ROOT / f"packs/{sc['pack']}.yaml")
    case = Case.open(Ledger(db), pack, ticket(sc["pack"]))
    reply = case.start()
    for n, turn in enumerate(sc["turns"]):
        where = f"{sc['id']} turn {n + 1}"
        if "say" in turn:
            reply = case.say(turn["say"], f"a{n}", turn.get("confidence", 1.0))
        elif "photo" in turn:
            at = ASSIGNED + timedelta(days=-1 if turn.get("before_ticket") else 1)
            reply = case.photo(photo(f"p{n}", turn["photo"], issues=turn.get("issues", ()), at=at))
        elif "skip" in turn:
            reply = case.skip(turn["skip"], turn["why"])
        elif turn.get("restart"):
            case.ledger.db.close()
            case = Case(Ledger(db), pack, "T1")
            reply = case.start()
        if "asks" in turn:
            got = [reply.asking_for, reply.reason] if reply.asking_for else None
            assert got == turn["asks"], f"{where}: {reply}"
        for bit in turn.get("reply_has", []):
            assert bit in reply.text, where
        assert reply.refused == turn.get("refused", False), where
    d = case.dossier()
    assert d["outcome"] == sc["outcome"]
    assert d["ledger"]["intact"]
    states = {r.claim_id: r.status.value for r in case.results()}
    for claim, want in sc.get("claims", {}).items():
        assert states[claim] == want, claim
