"""Speech through Sarvam: words from a recording, and a voice for the copilot's replies.

The recording is sent to Sarvam and then dropped. Only the words are kept in the case.
Sarvam gives no confidence for a transcript, so nothing here claims one: the photo is what checks a spoken value.
"""
from __future__ import annotations

import base64
import json

import httpx

URL = "https://api.sarvam.ai"
HEAR_MODEL, SPEAK_MODEL = "saaras:v4", "bulbul:v4-flash"
SPEAKER = {"hi-en": "simran_enhi_customer", "en": "simran_en_customer"}
LANG = {"hi-en": "hi-IN", "en": "en-IN"}
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mp4": "mp4", "audio/mpeg": "mp3", "audio/wav": "wav",
               "audio/x-wav": "wav", "audio/aac": "aac", "audio/x-m4a": "m4a"}
MAX_BYTES = 3_000_000            # Sarvam takes 30 seconds at most; the app stops at 28


class VoiceError(Exception):
    """`retry` is true when sending the same thing again later may work."""

    def __init__(self, message: str, retry: bool):
        super().__init__(message)
        self.retry = retry


class Sarvam:
    name = "sarvam"

    def __init__(self, key: str, client: httpx.Client | None = None):
        self._http = client or httpx.Client(timeout=httpx.Timeout(25, connect=8))
        self._headers = {"api-subscription-key": key}

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str] = ()) -> str:
        """The words in a recording: Hindi in Devanagari, English in Latin letters, numbers as digits."""
        kind = mime.split(";")[0].strip().lower()
        if kind not in AUDIO_TYPES:
            raise VoiceError("This kind of recording can't be used. Type instead.", retry=False)
        form = {"model": HEAR_MODEL, "mode": "codemix", "language_code": LANG[lang]}
        if terms:
            form["keyterms"] = json.dumps(list(terms)[:50], ensure_ascii=False)
        body = self._post("/speech-to-text", data=form, files={"file": (f"speech.{AUDIO_TYPES[kind]}", audio, kind)})
        words = body.get("transcript")
        if not isinstance(words, str):
            raise VoiceError("The voice service gave no words. Try again, or type.", retry=False)
        return words.strip()

    def speak(self, text: str, lang: str) -> bytes:
        body = self._post("/text-to-speech", json={
            "text": text, "language_code": LANG[lang], "model": SPEAK_MODEL, "speaker": SPEAKER[lang],
            "enable_preprocessing": True, "output_audio_codec": "mp3", "speech_sample_rate": 24000})
        try:
            return base64.b64decode(body["audios"][0], validate=True)
        except (KeyError, IndexError, TypeError, ValueError):
            raise VoiceError("The voice service gave no sound.", retry=False) from None

    def _post(self, path: str, **kw) -> dict:
        try:
            r = self._http.post(URL + path, headers=self._headers, **kw)
        except httpx.HTTPError:
            raise VoiceError("The voice service could not be reached.", retry=True) from None
        if r.status_code == 429 or r.status_code >= 500:
            raise VoiceError("The voice service is busy.", retry=True)
        if r.status_code in (401, 403):
            raise VoiceError("The voice service did not accept the key. Type instead, and check the settings.", retry=False)
        if r.status_code == 402:
            raise VoiceError("The voice account has no credit left. Type instead.", retry=False)
        try:
            body = r.json()
        except ValueError:
            body = None
        if r.status_code != 200 or not isinstance(body, dict):
            raise VoiceError("The voice service could not use that. Try again, or type.", retry=False)
        return body
