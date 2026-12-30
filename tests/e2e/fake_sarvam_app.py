"""The real app with a stand-in for Sarvam, so the browser test needs no key and no network."""
from pakka.api import create_app
from pakka.voice import AUDIO_TYPES


class FakeSarvam:
    def hear(self, audio, mime, lang, terms=()):
        assert mime.split(";")[0] in AUDIO_TYPES and len(audio) > 500
        return "earthing wire लगा दिया है"

    def speak(self, text, lang):
        return b"not real sound"


def create():
    return create_app(voice=FakeSarvam())
