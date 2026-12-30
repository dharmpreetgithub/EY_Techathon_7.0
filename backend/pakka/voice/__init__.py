"""Speech in and out. Listening and speaking are separate, and each service is one small adapter."""
from .base import MAX_BYTES, Listener, Speaker, VoiceError
from .choose import Voice, choose

__all__ = ["MAX_BYTES", "Listener", "Speaker", "Voice", "VoiceError", "choose"]
