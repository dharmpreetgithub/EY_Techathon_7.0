"""Checks the Sarvam key and the whole speech path. It uses a little of your credit.

python scripts/check_sarvam.py               the copilot's voice says fixed phrases, then Sarvam writes them down
python scripts/check_sarvam.py a.wav b.m4a   writes down your own recordings, 30 seconds at most each

The first form uses a clean computer voice, so it shows that the connection works. It is NOT an accuracy result.
"""
import mimetypes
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
from pakka.voice import Sarvam, VoiceError  # noqa: E402

PHRASES = ["reading चार point दो ohm है", "earthing wire लगा दिया है", "अभी नहीं हुआ, बाकी है",
           "शायद पाँच ohm होगा", "अब safe है ना?"]


def main() -> int:
    load_dotenv(ROOT / ".env")
    key = os.environ.get("SARVAM_API_KEY", "").strip()
    if not key:
        print("No key found. Put it after SARVAM_API_KEY= in the .env file, save, and run this again.")
        return 2
    sarvam, pack = Sarvam(key), load_pack(ROOT / "packs/solar_earthing.yaml")
    jobs = [(f, None) for f in sys.argv[1:]] or [(None, p) for p in PHRASES]
    for file, phrase in jobs:
        try:
            began = time.perf_counter()
            if phrase:
                sound, kind = sarvam.speak(phrase, "hi-en"), "audio/mpeg"
                print(f"\nSaid by the computer voice ({time.perf_counter() - began:.1f} s): {phrase}")
            else:
                sound, kind = Path(file).read_bytes(), mimetypes.guess_type(file)[0] or ""
                kind = {"audio/mp4a-latm": "audio/mp4", "video/webm": "audio/webm", "video/mp4": "audio/mp4"}.get(kind, kind)
                print(f"\nRecording: {file}")
            began = time.perf_counter()
            words = sarvam.hear(sound, kind, "hi-en", pack.vocabulary())
        except (VoiceError, OSError) as e:
            print(f"FAILED: {e}")
            return 1
        got = speech.parse(words)
        print(f"Heard ({time.perf_counter() - began:.1f} s): {words}")
        print(f"Understood: values={[(r.value, r.unit) for r in got.readings]} done={got.done} unsure={got.hedged} "
              f"for the reviewer={is_barred_question(words, pack.barred_patterns)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
