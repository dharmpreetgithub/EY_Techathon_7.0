"""Listening on this computer with faster-whisper. No account, no key, and the sound never leaves the machine.

Get the model once with scripts/get_local_speech.py. This never downloads anything by itself.
"""
from __future__ import annotations

import importlib.util
import io
import os
import threading
from pathlib import Path

import numpy as np

from .base import VoiceError, extension

NEEDED = ("model.bin", "config.json", "tokenizer.json")
RATE = 16_000


def is_ready(folder: Path) -> bool:
    return all((folder / f).exists() for f in NEEDED) and importlib.util.find_spec("faster_whisper") is not None


def samples(audio: bytes, mime: str) -> np.ndarray:
    extension(mime)
    from av import FFmpegError
    from faster_whisper import decode_audio
    try:
        return decode_audio(io.BytesIO(audio), sampling_rate=RATE)
    except (FFmpegError, ValueError, IndexError):
        raise VoiceError("That recording can't be read. Try again, or type.", retry=False) from None


class FasterWhisperListener:
    def __init__(self, folder: Path):
        self.name = f"local {folder.name}"     # for example "local faster-whisper-turbo"
        self._folder, self._model, self._lock = folder, None, threading.Lock()

    def warm(self) -> None:
        """Loads the model ahead of the first recording. A failure is reported when someone speaks."""
        try:
            with self._lock:
                self._ready()
        except VoiceError:
            pass

    def _ready(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            try:
                self._model = WhisperModel(str(self._folder), device="cpu", compute_type="int8",
                                           cpu_threads=min(8, os.cpu_count() or 4), local_files_only=True)
            except (RuntimeError, ValueError, OSError):
                raise VoiceError("The speech model on this computer could not be opened. Type instead.", retry=False) from None
        return self._model

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str] = ()) -> str:
        sound = samples(audio, mime)
        if len(sound) < RATE * 0.3 or float(np.abs(sound).max(initial=0)) < 0.01:
            return ""                          # Whisper invents words when it is given silence
        with self._lock:                       # one at a time, to keep memory use steady
            model = self._ready()
            try:
                parts, _ = model.transcribe(sound, language="en" if lang == "en" else "hi", task="transcribe", beam_size=5,
                                            vad_filter=True, condition_on_previous_text=False)
                return " ".join(p.text.strip() for p in parts).strip()
            except RuntimeError:
                raise VoiceError("The speech model on this computer failed. Try again, or type.", retry=False) from None
