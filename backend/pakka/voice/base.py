"""What every speech adapter has to do, and the errors they share."""
from __future__ import annotations

from typing import Protocol

import httpx

LANG = {"hi-en": "hi-IN", "en": "en-IN"}
AUDIO_TYPES = {"audio/webm": "webm", "audio/ogg": "ogg", "audio/mpeg": "mp3", "audio/wav": "wav", "audio/x-wav": "wav"}
MAX_BYTES = 3_000_000            # the app stops at 28 seconds, which is under 1 MB as WAV


class VoiceError(Exception):
    """`retry` is true when sending the same recording again later may work."""

    def __init__(self, message: str, retry: bool):
        super().__init__(message)
        self.retry = retry


class Listener(Protocol):
    name: str                    # kept with the evidence, so a reviewer can see what heard the words

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str]) -> str:
        """The words in a recording. The recording must not be kept."""


class Speaker(Protocol):
    name: str

    def speak(self, text: str, lang: str) -> bytes:
        """MP3 sound. Hindi arrives in Devanagari and English words in Latin letters."""


def extension(mime: str) -> tuple[str, str]:
    kind = mime.split(";")[0].strip().lower()
    if kind not in AUDIO_TYPES:
        raise VoiceError("This kind of recording can't be used. Type instead.", retry=False)
    return kind, AUDIO_TYPES[kind]


def post(client: httpx.Client, url: str, **kw) -> httpx.Response:
    """Sends one request and turns every failure into a VoiceError that never holds the key."""
    try:
        r = client.post(url, **kw)
    except httpx.HTTPError:
        raise VoiceError("The voice service could not be reached.", retry=True) from None
    if r.status_code == 429 or r.status_code >= 500:
        raise VoiceError("The voice service is busy.", retry=True)
    if r.status_code in (401, 403):
        raise VoiceError("The voice service did not accept the key. Type instead, and check the settings.", retry=False)
    if r.status_code == 402:
        raise VoiceError("The voice account has no credit left. Type instead.", retry=False)
    if r.status_code != 200:
        raise VoiceError("The voice service could not use that. Try again, or type.", retry=False)
    return r


def json_body(r: httpx.Response) -> dict:
    try:
        body = r.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        raise VoiceError("The voice service gave an answer that can't be read. Try again, or type.", retry=False)
    return body


def new_client() -> httpx.Client:
    return httpx.Client(timeout=httpx.Timeout(25, connect=8))
