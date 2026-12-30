"""Reads a Hindi-English transcript with fixed rules: numbers, done / not done, doubt.

This is the deterministic reader. A language model may be added beside it later, but
numbers and negatives keep this path so a misheard word cannot be silently smoothed over.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

_ROMAN = """zero=0 shunya=0 ek=1 one=1 do=2 two=2 teen=3 tin=3 three=3 char=4 chaar=4 four=4
paanch=5 panch=5 five=5 chhe=6 che=6 chhah=6 six=6 saat=7 sat=7 seven=7 aath=8 aat=8 eight=8
nau=9 nine=9 das=10 dus=10 ten=10 gyarah=11 eleven=11 barah=12 twelve=12 pandrah=15 fifteen=15
bees=20 twenty=20 pachees=25 tees=30 thirty=30 pachas=50 fifty=50 sau=100 hundred=100"""
_DEVA = """शून्य=0 एक=1 दो=2 तीन=3 चार=4 पांच=5 पाँच=5 पाच=5 छह=6 छः=6 छे=6 छ=6 छै=6 चह=6 सात=7 साथ=7 आठ=8 नौ=9 दस=10
ग्यारह=11 बारह=12 पंद्रह=15 बीस=20 पच्चीस=25 तीस=30 पचास=50 सौ=100
ज़ीरो=0 जीरो=0 वन=1 टू=2 थ्री=3 फोर=4 फ़ोर=4 फाइव=5 फ़ाइव=5 फाईव=5 सिक्स=6 सेवन=7 एट=8 नाइन=9 टेन=10"""
NUM = {k: int(v) for k, v in (p.split("=") for p in (_ROMAN + " " + _DEVA).split())}
POINT = re.compile(r"point|dashamlav|दशमलव|\.|प(?:्व|़)?[ाोॉ]?[ंँ]?[इईएय]?[िी]?[ंँ]?न?्?ट")     # "point" is spelt many ways in Hindi

# "do" and "sat" are also ordinary words, so alone they only count next to a unit or "point".
AMBIGUOUS = {"do", "दो", "sat", "ek", "एक", "one", "che", "छे", "छ", "चह", "वन", "टू", "एट", "साथ"}
CUT_SHORT = {"ती", "ति", "चा", "सा", "पा", "पाथ"}       # what is left when a number word is half heard

UNITS = {
    "ohm": {"ohm", "ohms", "om", "ओम", "ओं", "औम", "ओह्म", "ω"},
    "kiloohm": {"kiloohm", "kilohm", "kohm", "किलोओम"},
    "volt": {"volt", "volts", "v", "वोल्ट"},
    "bar": {"bar", "बार"},
}
NEG = {"nahi", "nahin", "nai", "nhi", "nahee", "not", "didn", "isn", "hasn", "haven", "no", "mat", "नहीं", "नही"}
PENDING = {"baaki", "baki", "pending", "बाकी", "बाखी"}
DONE = {"done", "tight", "fixed", "lagaya", "laga", "gaya", "diya", "complete",
        "गया", "दिया", "लगाया", "लगा", "टाइट"}
KAR_DIYA = re.compile(r"\b(kar|ho)\s+(di|dii|diya|liya|li|chuka|chuki)\b|(कर|हो)\s+(दी|दिया|लिया|ली|चुका|चुकी)(?![\u0900-\u097F])")
NO_PROBLEM = re.compile(
    r"(koi|कोई)\s+(problem|dikkat|issue|दिक्कत|प्रॉब्लम)\s+(nahi|nahin|नहीं|नही)|no (problem|issue)")
HEDGE = re.compile(r"\b(shayad|lagta|lagbhag|andaza|maybe|around|approx\w*|probably)\b|शायद|लगता|लगभग|अंदाज")


@dataclass(frozen=True)
class Reading:
    value: float
    unit: str | None
    span: str


@dataclass(frozen=True)
class Parsed:
    readings: list[Reading]
    done: bool | None        # True = says it is done, False = says it is not, None = neither
    hedged: bool


def _tokens(text: str) -> list[str]:
    # Combining marks split words in \w-style patterns, so Devanagari is matched as a run.
    return re.findall(r"\d+(?:\.\d+)?|[\u0900-\u097F]+|[a-zΩω]+|\.", text.lower())


def _unit(tok: str | None) -> str | None:
    if tok is None:
        return None
    for name, words in UNITS.items():
        if tok in words:
            return name
    return None


def _digits(toks: list[str], i: int) -> tuple[str, int]:
    """Digits after the decimal point: '4 point do paanch' -> '25'."""
    out = ""
    while i < len(toks):
        t = toks[i]
        if t.isdigit():
            out += t
        elif t in NUM and NUM[t] < 10:
            out += str(NUM[t])
        else:
            break
        i += 1
    return out, i


def _is_point(toks: list[str], i: int) -> bool:
    return 0 <= i < len(toks) and toks[i] != "." and bool(POINT.fullmatch(toks[i]))


def readings(text: str) -> list[Reading]:
    """Numbers with their units. If one side of a spoken "point" was not understood, the number is left out."""
    toks, out, i = _tokens(text), [], 0
    while i < len(toks):
        t = toks[i]
        if (t in NUM or t in CUT_SHORT) and i + 1 < len(toks) and re.fullmatch(r"0\.\d+", toks[i + 1]):
            i += 2                             # "teen point aath" can come back as "ती 0.8", which must not pass as 0.8
            continue
        is_digit = bool(re.fullmatch(r"\d+(?:\.\d+)?", t))
        if not (is_digit or t in NUM):
            i += 1
            continue
        start, whole = i, t if is_digit else str(NUM[t])
        j, pointed = i + 1, False
        if j < len(toks) and POINT.fullmatch(toks[j]) and "." not in whole:
            frac, k = _digits(toks, j + 1)
            if frac:
                whole, j, pointed = f"{whole}.{frac}", k, True
        half_heard = _is_point(toks, start - 1) or (not pointed and _is_point(toks, j))
        unit = _unit(toks[j] if j < len(toks) else None)
        if j + 1 < len(toks) and toks[j] in {"kilo", "किलो"} and _unit(toks[j + 1]) == "ohm":
            unit, j = "kiloohm", j + 1
        if unit:
            j += 1
        if not half_heard and (is_digit or pointed or unit or t not in AMBIGUOUS):
            out.append(Reading(float(whole), unit, " ".join(toks[start:j])))
        i = j
    return out


CLAUSE = re.compile(r"(?:[^,?!।.]|(?<=\d)\.(?=\d))+[,?!।.]?")
ASKING = re.compile(r"\?|\b(kya|kahan|kaise|kaun|kab|which|where|how|what)\b|क्या|कहाँ|कहां|कैसे|कौन|कब", re.I)


def clauses(text: str) -> list[str]:
    return [c.strip() for c in CLAUSE.findall(text) if c.strip()]


def parse(text: str) -> Parsed:
    low = text.lower()
    cleaned = NO_PROBLEM.sub(" ", low)
    # A question is not a report: "laga diya kya?" says nothing is done.
    toks = {t for c in clauses(cleaned) if not ASKING.search(c) for t in _tokens(c)}
    done: bool | None = None
    if toks & NEG or toks & PENDING:
        done = False
    elif toks & DONE or any(KAR_DIYA.search(c) for c in clauses(cleaned) if not ASKING.search(c)):
        done = True
    return Parsed(readings(text), done, bool(HEDGE.search(low)))
