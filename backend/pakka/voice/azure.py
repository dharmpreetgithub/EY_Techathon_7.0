"""Azure AI Speech: LLM Speech for listening, neural voices for speaking. One key and region cover both.

LLM Speech finds the languages itself, so one sentence may mix them. It returns 0 for confidence, which means
"not given", so the number is ignored.
"""
from __future__ import annotations

import json
import re
from xml.sax.saxutils import escape

import httpx

from .base import LANG, VoiceError, extension, json_body, new_client, post

VOICE = {"hi-en": "hi-IN-SwaraNeural", "en": "en-IN-NeerjaNeural"}
URDU_SCRIPT = re.compile(r"[\u0600-\u06FF]")


def _region(region: str) -> str:
    region = region.strip().lower().replace(" ", "")
    if not re.fullmatch(r"[a-z0-9]{3,40}", region):          # it becomes part of the address the key is sent to
        raise ValueError("AZURE_SPEECH_REGION should look like centralindia")
    return region


class AzureListener:
    name = "azure llm-speech"

    def __init__(self, key: str, region: str, client: httpx.Client | None = None):
        self._key, self._http = key, client or new_client()
        self._url = (f"https://{_region(region)}.api.cognitive.microsoft.com/speechtotext/transcriptions:transcribe"
                     "?api-version=2025-10-15")

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str] = ()) -> str:
        words = self._ask(audio, mime, terms, None)
        if URDU_SCRIPT.search(words):       # spoken Hindi and Urdu are close; ask again for Hindi letters
            words = self._ask(audio, mime, terms, LANG[lang])
        return words

    def _ask(self, audio: bytes, mime: str, terms: list[str], locale: str | None) -> str:
        kind, ext = extension(mime)
        want: dict = {"enhancedMode": {"enabled": True, "task": "transcribe"}}
        if terms:
            want["phraseList"] = {"phrases": list(terms)}
        if locale:
            want["locales"] = [locale]
        body = json_body(post(self._http, self._url, headers={"Ocp-Apim-Subscription-Key": self._key},
                              data={"definition": json.dumps(want)}, files={"audio": (f"speech.{ext}", audio, kind)}))
        try:
            return " ".join(p["text"] for p in body["combinedPhrases"]).strip()
        except (KeyError, TypeError):
            raise VoiceError("The voice service gave no words. Try again, or type.", retry=False) from None


class AzureSpeaker:
    name = "azure neural"

    def __init__(self, key: str, region: str, client: httpx.Client | None = None):
        self._key, self._http = key, client or new_client()
        self._url = f"https://{_region(region)}.tts.speech.microsoft.com/cognitiveservices/v1"

    def speak(self, text: str, lang: str) -> bytes:
        ssml = (f"<speak version='1.0' xml:lang='{LANG[lang]}'><voice name='{VOICE[lang]}'>{escape(text)}</voice></speak>")
        r = post(self._http, self._url, content=ssml.encode(), headers={
            "Ocp-Apim-Subscription-Key": self._key, "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "audio-24khz-48kbitrate-mono-mp3", "User-Agent": "field-evidence-copilot"})
        if not r.content:
            raise VoiceError("The voice service gave no sound.", retry=False)
        return r.content
