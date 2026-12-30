"""Prints one simulated case turn by turn. Usage: python scripts/demo.py [S06]"""
import sys
from datetime import timedelta
from pathlib import Path

import yaml

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "backend"), str(root / "tests")]
from conftest import ASSIGNED, photo, ticket  # noqa: E402
from pakka.ledger import Ledger  # noqa: E402
from pakka.pack import load_pack  # noqa: E402
from pakka.session import Case  # noqa: E402

want = sys.argv[1] if len(sys.argv) > 1 else "S06"
sc = next(s for s in yaml.safe_load((root / "scenarios/scenarios.yaml").read_text(encoding="utf-8"))["scenarios"] if s["id"] == want)
case = Case.open(Ledger(), load_pack(root / f"packs/{sc['pack']}.yaml"), ticket(sc["pack"]))
print(f"SIMULATED {sc['id']}: {sc['title']}\n\nCopilot: {case.start().text}")
for n, t in enumerate(sc["turns"]):
    if "say" in t:
        print(f"Technician: {t['say']}")
        r = case.say(t["say"], f"a{n}", t.get("confidence", 1.0))
    elif "photo" in t:
        print(f"[photo read as {t['photo']} {t.get('issues', '')}]")
        r = case.photo(photo(f"p{n}", t["photo"], issues=t.get("issues", ()),
                             at=ASSIGNED + timedelta(days=-1 if t.get("before_ticket") else 1)))
    elif "skip" in t:
        print(f"[skipped {t['skip']}: {t['why']}]")
        r = case.skip(t["skip"], t["why"])
    else:
        continue
    print(f"Copilot: {r.text}")
d = case.dossier()
print("\nResult:", d["outcome"])
for r in case.results():
    print(f"  {r.status.value:13} {r.statement}: {r.explanation}")
print("  refused questions:", d["questions_refused"])
