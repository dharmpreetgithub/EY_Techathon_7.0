"""Picks the speech adapters from the settings, and falls back when one fails.

SPEECH_TO_TEXT  auto, browser, demo, or a list in order such as "azure,local"
TEXT_TO_SPEECH  auto, browser, or a list such as "azure"
LOCAL_SPEECH_MODEL  turbo, or another model fetched with scripts/get_local_speech.py

"local" means faster-whisper, or the older sherpa-onnx copy of the model when only that one is there.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .azure import AzureListener, AzureSpeaker
from .base import Listener, Speaker, VoiceError
from .faster import FasterWhisperListener, is_ready as faster_ready
from .local import LocalListener, is_ready as sherpa_ready
from .sarvam import SarvamListener, SarvamSpeaker

AUTO = ("azure", "sarvam", "local")
GET_MODEL = "the local model. Run scripts/get_local_speech.py"


@dataclass
class Voice:
    listeners: list[Listener] = field(default_factory=list)      # tried in order
    speakers: list[Speaker] = field(default_factory=list)
    demo: bool = False                                           # the user picks a sample sentence instead of talking

    @property
    def listens(self) -> str:
        return "demo" if self.demo else "server" if self.listeners else "browser"

    @property
    def speaks(self) -> str:
        return "server" if self.speakers else "browser"

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str]) -> tuple[str, str]:
        """The words, and which service heard them."""
        return _first(self.listeners, lambda s: s.hear(audio, mime, lang, terms))

    def speak(self, text: str, lang: str) -> bytes:
        return _first(self.speakers, lambda s: s.speak(text, lang))[0]


def _first(services, ask):
    failed: list[VoiceError] = []
    for s in services:
        try:
            return ask(s), s.name
        except VoiceError as e:
            failed.append(e)
    if not failed:
        raise VoiceError("Live speech is not set up. Type instead.", retry=False)
    raise next((e for e in failed if e.retry), failed[0])


def choose(models: Path, env: Mapping[str, str] = os.environ) -> Voice:
    get = lambda name: env.get(name, "").strip()                 # noqa: E731
    azure = (get("AZURE_SPEECH_KEY"), get("AZURE_SPEECH_REGION"))
    sarvam = get("SARVAM_API_KEY")
    sherpa, faster = models / "whisper-turbo", models / f"faster-whisper-{get('LOCAL_SPEECH_MODEL').lower() or 'turbo'}"
    with_faster, with_sherpa = faster_ready(faster), sherpa_ready(sherpa)
    use_faster, use_sherpa = (lambda: FasterWhisperListener(faster)), (lambda: LocalListener(sherpa))
    listen = {"azure": (all(azure), lambda: AzureListener(*azure), "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION"),
              "sarvam": (bool(sarvam), lambda: SarvamListener(sarvam), "SARVAM_API_KEY"),
              "local": (with_faster or with_sherpa, use_faster if with_faster else use_sherpa, GET_MODEL),
              "faster-whisper": (with_faster, use_faster, GET_MODEL),
              "sherpa": (with_sherpa, use_sherpa, GET_MODEL + " --engine sherpa")}
    speak = {"azure": (all(azure), lambda: AzureSpeaker(*azure), "AZURE_SPEECH_KEY and AZURE_SPEECH_REGION"),
             "sarvam": (bool(sarvam), lambda: SarvamSpeaker(sarvam), "SARVAM_API_KEY")}
    wanted = get("SPEECH_TO_TEXT").lower() or "auto"
    return Voice(listeners=[] if wanted == "demo" else _pick("SPEECH_TO_TEXT", wanted, listen),
                 speakers=_pick("TEXT_TO_SPEECH", get("TEXT_TO_SPEECH").lower() or "auto", speak), demo=wanted == "demo")


def _pick(setting: str, wanted: str, known: dict) -> list:
    if wanted == "browser":
        return []
    if wanted == "auto":
        return [known[n][1]() for n in AUTO if n in known and known[n][0]]
    chosen = []
    for name in (n.strip() for n in wanted.split(",") if n.strip()):
        if name not in known:
            raise ValueError(f"{setting}: '{name}' is not one of {', '.join(['auto', 'browser', *known])}")
        ready, make, needs = known[name]
        if not ready:
            raise ValueError(f"{setting} is set to '{name}', which needs {needs}")
        chosen.append(make())
    return chosen
