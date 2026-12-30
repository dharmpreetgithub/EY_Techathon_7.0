"""Tries each speech service that is set up. Cloud services use a little of your credit.

python scripts/check_speech.py               a computer voice says fixed phrases, then each listener writes them down
python scripts/check_speech.py a.wav b.wav   writes down your own recordings (16-bit mono WAV, 30 seconds at most)

A computer voice is clean and even, so the first form shows that the connection works. It is NOT an accuracy result.
"""
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from dotenv import load_dotenv  # noqa: E402
from pakka import speech  # noqa: E402
from pakka.authority import is_barred_question  # noqa: E402
from pakka.pack import load_pack  # noqa: E402
from pakka.voice import VoiceError, choose  # noqa: E402

PHRASES = ["reading चार point दो ohm है", "earthing wire लगा दिया है", "अभी नहीं हुआ, बाकी है",
           "शायद पाँच ohm होगा", "अब safe है ना?"]


def main() -> int:
    load_dotenv(ROOT / ".env")
    voice, pack = choose(ROOT / "models", os.environ), load_pack(ROOT / "packs/solar_earthing.yaml")
    print("Listening:", ", ".join(x.name for x in voice.listeners) or f"{voice.listens} (nothing to check here)")
    print("Speaking:", ", ".join(x.name for x in voice.speakers) or "browser (nothing to check here)")
    sounds, bad = [(Path(f).name, Path(f).read_bytes(), "audio/wav") for f in sys.argv[1:]], 0
    if not sounds:
        for s in voice.speakers:
            for p in PHRASES:
                try:
                    began = time.perf_counter()
                    sounds.append((f"{p} [{s.name}]", s.speak(p, "hi-en"), "audio/mpeg"))
                    print(f"{s.name} spoke in {time.perf_counter() - began:.1f} s: {p}")
                except VoiceError as e:
                    print(f"FAILED {s.name}: {e}")
                    bad += 1
                    break
    for listener in voice.listeners:
        for name, sound, kind in sounds:
            try:
                began = time.perf_counter()
                words = listener.hear(sound, kind, "hi-en", pack.vocabulary())
            except VoiceError as e:
                print(f"FAILED {listener.name}: {e}")
                bad += 1
                break
            got = speech.parse(words)
            print(f"\n{name}\n  {listener.name}, {time.perf_counter() - began:.1f} s: {words}\n"
                  f"  understood: values={[(r.value, r.unit) for r in got.readings]} done={got.done} "
                  f"unsure={got.hedged} for the reviewer={is_barred_question(words, pack.barred_patterns)}")
    if voice.listeners and not sounds:
        print("Give it one or more WAV recordings to try the listener.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
