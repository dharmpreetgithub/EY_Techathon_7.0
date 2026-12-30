"""What the copilot must never conclude. Checked in code on the way in and on the way out."""
from __future__ import annotations

import re

GENERIC_BARRED = [
    r"\bsafe\b", r"\bsafety\b", r"सेफ", r"सुरक्षित", r"\bsurakshit\b",
    r"\bcertif(y|ied|icate)\b", r"\bguarantee\b", r"\bfit for use\b",
    r"\b(pass|approve|approved)\b", r"सेफ्टी", r"सर्टिफ", r"गारंटी", r"अप्रूव",
]
QUESTION = re.compile(r"\?|\b(kya|na|right|is it|can i|should i)\b|क्या|(?<![\u0900-\u097F])(?:है|ह)?ना(?![\u0900-\u097F])|chalu kar|चालू कर", re.I)

REFUSAL = {
    "hi-en": "Yeh main decide nahi kar sakta. Aapka sawaal qualified reviewer ke liye note kar liya hai.",
    "en": "I can't decide that. I have noted your question for the qualified reviewer.",
}

# Affirmative conclusions that no generated reply may contain.
_OUTBOUND = re.compile(
    r"\b(is|are|it's|now|hai|bilkul)\s+(now\s+|fully\s+|completely\s+)?(safe|certified|approved)\b"
    r"|\b(safe|surakshit)\s+(hai|he|to use|to operate)\b|सुरक्षित है|सेफ है"
    r"|\brepair (is )?(verified|successful|adequate)\b", re.I)


class AuthorityError(ValueError):
    """A reply tried to state something only a qualified person may decide."""


def is_barred_question(text: str, extra: list[str]) -> bool:
    hit = any(re.search(p, text, re.I) for p in [*GENERIC_BARRED, *extra])
    return hit and bool(QUESTION.search(text))


def check_outbound(text: str) -> str:
    if _OUTBOUND.search(text):
        raise AuthorityError(text)
    return text
