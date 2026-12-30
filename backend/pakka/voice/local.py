"""Listening on this computer with Whisper turbo. No account, no key, and the sound never leaves the machine.

Get the model once with scripts/get_local_speech.py. Speaking is left to the browser, which also works offline.
"""
from __future__ import annotations

import base64
import io
import threading
import wave
from pathlib import Path

import numpy as np

from .base import VoiceError, extension

FILES = ("turbo-encoder.int8.onnx", "turbo-decoder.int8.onnx", "turbo-tokens.txt")
BYTE = 0xE000                    # private characters that stand for single bytes, see whole_letters()


def is_ready(folder: Path) -> bool:
    if not all((folder / f).exists() for f in FILES):
        return False
    try:
        import sherpa_onnx  # noqa: F401
    except ImportError:
        return False
    return True


def safe_tokens(source: Path) -> Path:
    """Whisper can split one Hindi letter over several tokens, and the library drops those pieces.

    This writes a copy of the token list in which each piece is spelt with stand-in characters that survive.
    """
    target = source.with_name("tokens-safe.txt")
    if not target.exists():
        out = []
        for line in source.read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) == 2:
                raw = base64.b64decode(parts[0])
                try:
                    raw.decode()
                except UnicodeDecodeError:
                    line = f"{base64.b64encode(''.join(chr(BYTE + b) for b in raw).encode()).decode()} {parts[1]}"
            out.append(line)
        target.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    return target


def whole_letters(text: str) -> str:
    """Joins the stand-in characters back into letters."""
    raw = b"".join(bytes([ord(c) - BYTE]) if BYTE <= ord(c) < BYTE + 256 else c.encode() for c in text)
    return raw.decode("utf-8", "ignore").strip()


def samples(audio: bytes, mime: str) -> tuple[int, np.ndarray]:
    if extension(mime)[1] != "wav":
        raise VoiceError("This recording can't be used on this computer. Type instead.", retry=False)
    try:
        with wave.open(io.BytesIO(audio)) as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1 or not 8000 <= w.getframerate() <= 48000:
                raise wave.Error("format")
            return w.getframerate(), np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    except (wave.Error, EOFError, ValueError):
        raise VoiceError("That recording can't be read. Try again, or type.", retry=False) from None


class LocalListener:
    name = "local whisper-turbo"

    def __init__(self, folder: Path):
        self._folder, self._model, self._lock = folder, None, threading.Lock()

    def _load(self):
        import sherpa_onnx
        f = self._folder
        return sherpa_onnx.OfflineRecognizer.from_whisper(
            encoder=str(f / FILES[0]), decoder=str(f / FILES[1]), tokens=str(safe_tokens(f / FILES[2])),
            language="hi", task="transcribe", num_threads=4)

    def hear(self, audio: bytes, mime: str, lang: str, terms: list[str] = ()) -> str:
        rate, sound = samples(audio, mime)
        if len(sound) < rate * 0.3 or float(np.abs(sound).max(initial=0)) < 0.01:
            return ""                          # Whisper invents words when it is given silence
        # The library allows few words per second of sound, too few for Hindi. Added silence raises that limit.
        seconds = len(sound) / rate
        padded = np.zeros(int(max(seconds, min(29, 4 * seconds + 2)) * rate), np.float32)
        padded[:len(sound)] = sound
        with self._lock:                       # one at a time: it uses about 2 GB of memory
            self._model = self._model or self._load()
            stream = self._model.create_stream()
            stream.accept_waveform(rate, padded)
            self._model.decode_stream(stream)
            return whole_letters(stream.result.text)
