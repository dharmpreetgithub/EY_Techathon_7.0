"""Chooses the one most useful request and words it. Wording is fixed, so it can be tested."""
from __future__ import annotations

import re

from .models import ClaimResult, ClaimStatus as S, Reason as R
from .pack import TaskPack

ORDER = {S.CONTRADICTED: 0, S.UNCLEAR: 1, S.MISSING: 2}

TEXT = {
    "hi-en": {
        R.NO_PHOTO: "{ask}",
        R.REPORTED_NOT_DONE: "Theek hai, {subject} abhi baaki hai. Ho jaye to batana. {ask}",
        R.NO_SPOKEN_VALUE: "Photo mil gayi. {subject} ki reading bol kar bataiye.",
        R.BLURRED: "Photo blur hai. {subject} ki ek aur photo, thoda paas se.",
        R.DARK: "Photo mein andhera hai. {subject} ki photo roshni mein lijiye.",
        R.STALE: "Yeh photo ticket milne se pehle ki hai. {subject} ki abhi ki photo lijiye.",
        R.NO_TIME: "Is photo mein time nahi hai. {subject} ki photo app ke camera se lijiye.",
        R.NOT_NEW: "Yeh purani photo hai. {subject} ki abhi nayi photo lijiye.",
        R.REUSED: "Yeh photo doosre kaam mein use ho chuki hai. {subject} ki nayi photo lijiye.",
        R.OFF_SITE: "Yeh photo site se door ki hai. {subject} ki photo site par lijiye.",
        R.WRONG_SUBJECT: "Is photo mein {subject} nahi dikh raha. {ask}",
        R.LOW_CONFIDENCE: "Photo saaf padh nahi paya. {subject} ki ek aur photo lijiye.",
        R.ANALOG_DISPLAY: "Yeh dial wala meter hai. Digital meter ki photo lijiye, ya reviewer dekhega.",
        R.HEDGED: "Pakki reading chahiye. {subject} ki reading meter dekh kar boliye.",
        R.NO_VALUE: "Value padh nahi paya. {subject} ki photo paas se lijiye.",
        R.UNIT_MISMATCH: "Meter {photo} dikha raha hai, humein {needed} chahiye. Setting check karke nayi photo lijiye.",
        R.SPEECH_PHOTO_DISAGREE: "Aapne {spoken} bola, photo mein mujhe {photo} dikh raha hai. Dobara check karke nayi photo lijiye.",
        R.TICKET_MISMATCH: "Ticket par {ticket} hai, photo mein {photo}. Kya yeh sahi unit hai? Sahi label ki photo lijiye.",
        R.LOOKALIKE_CHARS: "Ticket par {ticket}, photo mein {photo}. Milte-julte akshar hain. Label ki paas se photo lijiye.",
        R.NOT_REFRESHED: "Pehle do alag value aayi thi. Ek nayi photo lijiye, tabhi pakka hoga.",
        R.OUT_OF_LIMIT: "Value {measured} hai, limit {limit} hai. Supervisor ko batayein, ya dobara check karke nayi photo lijiye.",
    },
    "en": {
        R.NO_PHOTO: "{ask}",
        R.REPORTED_NOT_DONE: "Okay, {subject} is still pending. Tell me when it is done. {ask}",
        R.NO_SPOKEN_VALUE: "I have the photo. Please say the reading for {subject}.",
        R.BLURRED: "The photo is blurred. Please take one more of {subject}, a little closer.",
        R.DARK: "The photo is too dark. Please take {subject} again in better light.",
        R.STALE: "This photo is older than the ticket. Please take {subject} now.",
        R.NO_TIME: "This photo has no time on it. Please take {subject} with the app camera.",
        R.NOT_NEW: "This is an earlier photo. Please take a new one of {subject} now.",
        R.REUSED: "This photo was used in another job. Please take a new one of {subject}.",
        R.OFF_SITE: "This photo was taken away from the site. Please take {subject} at the site.",
        R.WRONG_SUBJECT: "I can't see {subject} in this photo. {ask}",
        R.LOW_CONFIDENCE: "I could not read the photo clearly. Please take {subject} again.",
        R.ANALOG_DISPLAY: "This is a dial meter. Please photograph a digital one, or the reviewer will check it.",
        R.HEDGED: "I need a firm reading. Please read {subject} from the meter.",
        R.NO_VALUE: "I could not read the value. Please take {subject} from closer.",
        R.UNIT_MISMATCH: "The meter shows {photo}, but I need {needed}. Check the setting and take a new photo.",
        R.SPEECH_PHOTO_DISAGREE: "You said {spoken}. In the photo I see {photo}. Please check again and take a new photo.",
        R.TICKET_MISMATCH: "The ticket says {ticket}, the photo shows {photo}. Is this the right unit? Please take the correct label.",
        R.LOOKALIKE_CHARS: "The ticket says {ticket}, the photo shows {photo}. Some characters look alike. Please take the label from closer.",
        R.NOT_REFRESHED: "We had two different values earlier. Please take one new photo to settle it.",
        R.OUT_OF_LIMIT: "The value is {measured} and the limit is {limit}. Tell your supervisor, or check again and take a new photo.",
    },
}


def pick(pack: TaskPack, results: list[ClaimResult], given_up: set[str]) -> ClaimResult | None:
    open_ = [r for r in results if r.status in ORDER and r.claim_id not in given_up]
    if not open_:
        return None
    index = {c.id: n for n, c in enumerate(pack.claims)}
    return min(open_, key=lambda r: (ORDER[r.status], pack.claim(r.claim_id).priority, index[r.claim_id]))


# Plain-word values the engine reports, as they should be spoken.
SPOKEN = {"hi-en": {"done": "kaam ho gaya", "not done": "abhi nahi hua", "shown": "kaam hua",
                    "not shown": "woh nahi"}, "en": {"done": "it is done", "not done": "it is not done",
                                                       "shown": "it done", "not shown": "that it is not there"}}


def word(pack: TaskPack, result: ClaimResult, lang: str) -> str:
    spec = pack.claim(result.claim_id)
    details = {k: SPOKEN[lang].get(v, v) for k, v in result.details.items() if k not in ("ask", "subject")}
    text = TEXT[lang][result.reason].format(ask=spec.ask[lang], subject=spec.subject.get(lang, spec.statement), **details)
    return re.sub(r"(^|[.?!] )([a-z])", lambda m: m[1] + m[2].upper(), text)
