"""Sarvam: Saaras v4 for listening, Bulbul v4 Flash for speaking. One key covers both."""
from __future__ import annotations

import base64
import json

import httpx

from .base import LANG, VoiceError, extension, json_body, new_client, post

URL = "https://api.sarvam.ai"
SPEAKER = {"hi-en": "simran_enhi_customer", "en": "simran_en_customer"}


class SarvamListener:
    name = "sarvam saaras:v4"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self._key, self._http = key, client or new_client()

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str] = ()) -> str:
        kind, ext = extension(mime)
        form = {"model": "saaras:v4", "mode": "codemix", "language_code": LANG[lang]}
        if terms:
            form["keyterms"] = json.dumps(list(terms)[:50], ensure_ascii=False)
        body = json_body(post(self._http, f"{URL}/speech-to-text", headers={"api-subscription-key": self._key},
                              data=form, files={"file": (f"speech.{ext}", audio, kind)}))
        words = body.get("transcript")
        if not isinstance(words, str):
            raise VoiceError("The voice service gave no words. Try again, or type.", retry=False)
        return words.strip()


class SarvamSpeaker:
    name = "sarvam bulbul:v4-flash"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self._key, self._http = key, client or new_client()

    def speak(self, text: str, lang: str) -> bytes:
        body = json_body(post(self._http, f"{URL}/text-to-speech", headers={"api-subscription-key": self._key}, json={
            "text": text, "language_code": LANG[lang], "model": "bulbul:v4-flash", "speaker": SPEAKER[lang],
            "enable_preprocessing": True, "output_audio_codec": "mp3", "speech_sample_rate": 24000}))
        try:
            return base64.b64decode(body["audios"][0], validate=True)
        except (KeyError, IndexError, TypeError, ValueError):
            raise VoiceError("The voice service gave no sound.", retry=False) from None
