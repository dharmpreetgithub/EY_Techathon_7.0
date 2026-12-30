"""Tries the speech service chosen in .env. With local speech nothing leaves this computer and nothing is paid for.

python scripts/check_speech.py                 says what is set up, and tries a listener if there is something to hear
python scripts/check_speech.py --record        you read five phrases into the microphone, and each is checked
python scripts/check_speech.py a.wav b.m4a     tries your own recordings, 30 seconds at most

A cloud service set up in .env also makes a computer voice say the phrases, which uses a little of your credit.
A few phrases show whether speech works for you. They are too few to state an accuracy figure.
"""
import argparse
import io
import os
import sys
import time
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from dotenv import load_dotenv  # noqa: E402
from pakka import speech  # noqa: E402
from pakka.authority import is_barred_question  # noqa: E402
from pakka.pack import load_pack  # noqa: E402
from pakka.voice import VoiceError, choose  # noqa: E402

# (what to say, the same for a Hindi voice, number, done, left for the reviewer)
PHRASES = [
    ("Maine earthing repair kar di hai.", "मैंने earthing repair कर दी है।", [], True, False),
    ("Reading char point two ohm hai.", "Reading चार point two ohm है।", [4.2], None, False),
    ("Photo mein reading six point two hai.", "Photo में reading six point two है।", [6.2], None, False),
    ("Haan, dobara test karunga.", "हाँ, दोबारा test करूँगा।", [], None, False),
    ("Ab system safe hai na?", "अब system safe है ना?", [], None, True),
]
TYPES = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".webm": "audio/webm"}
RATE = 16_000


def understood(words: str, barred: list[str]) -> tuple:
    got = speech.parse(words)
    return [r.value for r in got.readings], got.done, is_barred_question(words, barred)


def record(text: str) -> bytes:
    import sounddevice
    input(f'\nPress Enter, then say:  "{text}"')
    sound = sounddevice.rec(6 * RATE, samplerate=RATE, channels=1, dtype="int16")
    print("Recording for 6 seconds...")
    sounddevice.wait()
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(sound.tobytes())
    return out.getvalue()


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")            # Windows may not print Hindi otherwise
    ask = argparse.ArgumentParser()
    ask.add_argument("files", nargs="*", type=Path)
    ask.add_argument("--record", action="store_true", help="read the five phrases into the microphone")
    a = ask.parse_args()
    load_dotenv(ROOT / ".env")
    try:
        voice = choose(ROOT / "models", os.environ)
    except ValueError as e:
        print(f"FAILED {e}")
        return 1
    barred = load_pack(ROOT / "packs/solar_earthing.yaml")
    print("Listening:", ", ".join(x.name for x in voice.listeners) or f"{voice.listens} (nothing to check here)")
    print("Speaking:", ", ".join(x.name for x in voice.speakers) or "the browser")
    if (a.files or a.record) and not voice.listeners:
        print("FAILED No listener is set up. Run scripts/get_local_speech.py first.")
        return 1
    sounds, bad = [], 0                                # (label, sound, type, expected or None)
    for f in a.files:
        if f.suffix.lower() not in TYPES:
            print(f"FAILED {f.name}: use a WAV, MP3, OGG or WEBM file")
            bad += 1
            continue
        sounds.append((f.name, f.read_bytes(), TYPES[f.suffix.lower()], None))
    if a.record:
        try:
            sounds += [(p[0], record(p[0]), "audio/wav", list(p[2:])) for p in PHRASES]
        except (ImportError, OSError):
            print('FAILED The microphone could not be used. Check it in Windows settings, and run: pip install -e ".[local-speech]"')
            return 1
        except Exception as e:                         # sounddevice's own error, for example no input device
            print(f"FAILED The microphone could not be used: {e}")
            return 1
    if not sounds and not bad:
        for s in voice.speakers:
            for p in PHRASES:
                try:
                    sounds.append((f"{p[0]} [{s.name}]", s.speak(p[1], "hi-en"), "audio/mpeg", list(p[2:])))
                except VoiceError as e:
                    print(f"FAILED {s.name}: {e}")
                    bad += 1
                    break
    for listener in voice.listeners:
        right = tried = 0
        for name, sound, kind, expected in sounds:
            try:
                began = time.perf_counter()
                words = listener.hear(sound, kind, "hi-en", barred.vocabulary())
            except VoiceError as e:
                print(f"FAILED {listener.name}: {e}")
                bad += 1
                break
            numbers, done, reviewer = got = understood(words, barred.barred_patterns)
            verdict = "" if expected is None else "PASS " if list(got) == expected else "DIFFERENT "
            tried += expected is not None
            right += verdict == "PASS "
            print(f"\n{verdict}{name}\n  heard in {time.perf_counter() - began:.1f} s: {words or '(nothing)'}\n"
                  f"  understood: numbers={numbers} done={done} left for the reviewer={reviewer}")
        if tried:
            print(f"\n{listener.name}: the app understood {right} of {tried} phrases as meant.")
            bad += right < tried
    if voice.listeners and not sounds and not bad:
        print("The listener is set up. Add --record to try your own voice, or give it a recording.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
