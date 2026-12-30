"""The real app with a stand-in for the speech service, so the browser test needs no key and no network."""
from pathlib import Path

from pakka.api import create_app
from pakka.voice import Voice, choose

ROOT = Path(__file__).resolve().parents[2]


class Stand:
    name = "stand-in"

    def hear(self, audio, mime, lang, terms=()):
        assert mime == "audio/wav" and audio[:4] == b"RIFF" and len(audio) > 5000
        return "earthing wire लगा दिया है"

    def speak(self, text, lang):
        return b"not real sound"


def create():
    return create_app(voice=Voice([Stand()], [Stand()]))


def demo():
    return create_app(voice=Voice(demo=True))


def local():
    """The real model on this computer."""
    return create_app(voice=choose(ROOT / "models", {"SPEECH_TO_TEXT": "local", "TEXT_TO_SPEECH": "browser"}))
