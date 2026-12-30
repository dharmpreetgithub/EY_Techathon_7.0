"""The verification engine: a pure function from ordered evidence to claim results.

It calls no model. A confidence score can only lower a claim to "unclear", never raise it.
Once two sources have disagreed, only a photo taken after the disagreement can settle it.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime

from .models import (CaseOutcome, ClaimResult, ClaimStatus as S, Evidence, Observation,
                     Reason as R, Ticket)
from .pack import ClaimSpec, TaskPack

LOOKALIKE = str.maketrans({"O": "0", "Q": "0", "I": "1", "L": "1", "B": "8", "S": "5", "Z": "2"})


@dataclass(frozen=True)
class Item:
    seq: int
    ev: Evidence
    obs: Observation | None
    problem: R | None          # why this photo cannot be used


def _metres(a: float, b: float, c: float, d: float) -> float:
    la, lb = math.radians(a), math.radians(c)
    h = (math.sin((lb - la) / 2) ** 2
         + math.cos(la) * math.cos(lb) * math.sin(math.radians(d - b) / 2) ** 2)
    return 12_742_000 * math.asin(math.sqrt(h))


def _photo_problem(ev: Evidence, obs: Observation, ticket: Ticket, pack: TaskPack, reused: set[str]) -> R | None:
    if ev.sha256 in reused:
        return R.REUSED
    if ev.captured_at is None:
        return R.NO_TIME
    if ev.captured_at < ticket.assigned_at:
        return R.STALE
    if None not in (ev.lat, ev.lon, ticket.lat, ticket.lon) and \
            _metres(ev.lat, ev.lon, ticket.lat, ticket.lon) > pack.site_radius_m:
        return R.OFF_SITE
    if ev.issues:
        return R.BLURRED if "blurred" in ev.issues else R.DARK
    if obs.confidence < pack.min_confidence:
        return R.LOW_CONFIDENCE
    if obs.display == "analog":
        return R.ANALOG_DISPLAY
    return None


def _norm(v: object) -> str:
    return "".join(ch for ch in str(v).upper() if ch.isalnum())


def _fmt(v: object, unit: str | None = None) -> str:
    text = f"{v:g}" if isinstance(v, float) else str(v)
    return f"{text} {unit}" if unit else text


def _ref(item: Item) -> str:
    return f"{item.ev.id}#{item.obs.locator}"


def evaluate_claim(spec: ClaimSpec, evidence: list[tuple[int, Evidence]], ticket: Ticket,
                   pack: TaskPack, today: date, reused: set[str] = frozenset()) -> ClaimResult:
    def out(status, reason, why, items=(), value=None, unit=None, **details):
        return ClaimResult(claim_id=spec.id, statement=spec.statement, status=status, reason=reason,
                           explanation=why, value=value, unit=unit,
                           evidence=[_ref(i) for i in items if i and i.obs],
                           details={k: str(v) for k, v in details.items()})

    if spec.kind == "expert_only":
        return out(S.EXPERT_ONLY, R.EXPERT, "Only a qualified person can decide this.")

    photo: Item | None = None      # latest photo that can be used
    bad: Item | None = None        # latest photo that cannot
    said: Item | None = None       # latest firm spoken statement
    vague: Item | None = None      # latest hedged spoken statement
    dispute: int = 0               # when the sources last disagreed
    seen: set[str] = set()         # image files already given for this claim

    for seq, ev in evidence:
        for obs in (o for o in ev.observations if o.claim_id == spec.id):
            if ev.source == "speech":
                item = Item(seq, ev, obs, None)
                if obs.hedged or obs.confidence < pack.min_confidence:
                    vague = item
                else:
                    said = item
            else:
                problem = _photo_problem(ev, obs, ticket, pack, set(reused))
                # Sending the old picture again, or an older one, is not a new look at the work.
                if not problem and (ev.sha256 in seen or dispute and photo and ev.captured_at < photo.ev.captured_at):
                    problem = R.NOT_NEW
                seen.add(ev.sha256)
                item = Item(seq, ev, obs, problem)
                if problem:
                    bad = item
                else:
                    # A re-measurement replaces the spoken value given for the old photo.
                    if spec.kind == "measurement" and photo and said and _disagree(spec, obs, said.obs):
                        said = None
                    # "Not done yet" followed by a photo of it done is progress, not a conflict.
                    if spec.kind == "presence" and said and said.obs.visible is False and obs.visible:
                        said = None
                    photo, bad = item, None
        if photo and said and _disagree(spec, photo.obs, said.obs):
            dispute = max(photo.seq, said.seq)

    if spec.kind == "presence" and said and said.obs.visible is False and not photo:
        return out(S.MISSING, R.REPORTED_NOT_DONE, "The worker says this is not done yet.", [said])

    # A newer unusable photo does not erase an older good one, unless that one is in dispute.
    if photo is None or (bad and dispute):
        if bad:
            return out(S.UNCLEAR, bad.problem, _PHOTO_WHY[bad.problem], [bad])
        if photo is None:
            why = "The worker says this is done, but no photo supports it." if said else "No photo yet."
            return out(S.MISSING, R.NO_PHOTO, why, [said] if said else [])

    if spec.kind == "presence":
        if photo.obs.visible is False:
            if said and said.obs.visible:
                return out(S.CONTRADICTED, R.SPEECH_PHOTO_DISAGREE,
                           "The worker says this is done, but the photo does not show it.", [said, photo],
                           spoken="done", photo="not shown")
            return out(S.UNCLEAR, R.WRONG_SUBJECT, "The photo does not show this item.", [photo])
        if photo.obs.visible is None:
            return out(S.UNCLEAR, R.WRONG_SUBJECT, "The photo does not settle this.", [photo])
        if said and said.obs.visible is False:
            return out(S.CONTRADICTED, R.SPEECH_PHOTO_DISAGREE,
                       "The photo shows this, but the worker says it is not done.", [said, photo],
                       spoken="not done", photo="shown")
        if dispute and photo.seq <= dispute:
            return _stale_dispute(out, said, photo)
        return out(S.SUPPORTED, R.OK, "A clear, recent photo shows this.", [photo, said])

    if photo.obs.value is None:
        return out(S.UNCLEAR, R.NO_VALUE, "No value could be read from the photo.", [photo])

    if spec.kind == "identity":
        want, got = ticket.fields.get(spec.ticket_field, ""), str(photo.obs.value)
        if _norm(want) == _norm(got):
            return out(S.SUPPORTED, R.OK, "The value in the photo matches the ticket.", [photo], value=got)
        if _norm(want).translate(LOOKALIKE) == _norm(got).translate(LOOKALIKE):
            return out(S.UNCLEAR, R.LOOKALIKE_CHARS,
                       "The photo and ticket differ only in characters that look alike.", [photo],
                       ticket=want, photo=got)
        return out(S.CONTRADICTED, R.TICKET_MISMATCH, "The photo shows a different value from the ticket.",
                   [photo], ticket=want, photo=got)

    if spec.kind == "date":
        try:
            seen = date.fromisoformat(str(photo.obs.value))
        except ValueError:
            return out(S.UNCLEAR, R.NO_VALUE, "The date in the photo could not be read.", [photo])
        age = (today - seen).days
        if age < 0 or age > spec.rule.max_age_days:
            return out(S.CONTRADICTED, R.OUT_OF_LIMIT,
                       f"The date {seen} is outside the supplied limit of {spec.rule.max_age_days} days.",
                       [photo], value=str(seen), measured=seen, limit=f"{spec.rule.max_age_days} days")
        return out(S.SUPPORTED, R.OK, "The date in the photo is within the supplied limit.", [photo], value=str(seen))

    # measurement
    rule, unit = spec.rule, photo.obs.unit
    if unit and unit != rule.unit:
        return out(S.UNCLEAR, R.UNIT_MISMATCH, f"The photo shows {unit}, but this check needs {rule.unit}.", [photo],
                   photo=_fmt(photo.obs.value, unit), needed=rule.unit)
    try:
        value = float(photo.obs.value)
    except (TypeError, ValueError):
        return out(S.UNCLEAR, R.NO_VALUE, "The number in the photo could not be read.", [photo])
    if spec.needs_speech:
        if said is None or said.obs.value is None:
            if vague:
                return out(S.UNCLEAR, R.HEDGED, "The spoken reading was not certain.", [photo, vague])
            return out(S.MISSING, R.NO_SPOKEN_VALUE, "The photo has a reading, but it was not spoken.", [photo],
                       photo=_fmt(value, rule.unit))
        if _disagree(spec, photo.obs, said.obs):
            return out(S.CONTRADICTED, R.SPEECH_PHOTO_DISAGREE, "The spoken reading and the photo do not match.",
                       [said, photo], spoken=_fmt(float(said.obs.value), said.obs.unit or rule.unit),
                       photo=_fmt(value, rule.unit))
        if dispute and photo.seq <= dispute:
            return _stale_dispute(out, said, photo)
    if (rule.max is not None and value > rule.max) or (rule.min is not None and value < rule.min):
        limit = " and ".join(x for x in (f"at least {rule.min:g}" if rule.min is not None else "",
                                         f"at most {rule.max:g}" if rule.max is not None else "") if x)
        return out(S.CONTRADICTED, R.OUT_OF_LIMIT,
                   f"The recorded {_fmt(value, rule.unit)} is outside the supplied limit ({limit} {rule.unit}).",
                   [photo, said], value=value, unit=rule.unit, measured=_fmt(value, rule.unit),
                   limit=f"{limit} {rule.unit}")
    return out(S.SUPPORTED, R.OK, "The recorded value is within the supplied limit.", [photo, said],
               value=value, unit=rule.unit)


def _stale_dispute(out, said, photo):
    return out(S.UNCLEAR, R.NOT_REFRESHED,
               "The sources disagreed earlier. A new photo is needed to settle it.", [said, photo])


def _disagree(spec: ClaimSpec, photo: Observation, said: Observation) -> bool:
    if spec.kind == "presence":
        return None not in (photo.visible, said.visible) and photo.visible != said.visible
    if spec.kind == "measurement" and spec.needs_speech and None not in (photo.value, said.value):
        try:
            gap = abs(float(photo.value) - float(said.value))
        except ValueError:
            return False
        return gap > spec.rule.tolerance + 1e-9 or (said.unit or spec.rule.unit) != (photo.unit or spec.rule.unit)
    return False


_PHOTO_WHY = {
    R.REUSED: "This same photo was already used in another case.",
    R.NOT_NEW: "This photo was already given, or is older than the one in question.",
    R.NO_TIME: "The photo has no capture time.",
    R.STALE: "The photo was taken before this ticket was assigned.",
    R.OFF_SITE: "The photo was taken away from the job site.",
    R.BLURRED: "The photo is blurred.",
    R.DARK: "The photo is too dark.",
    R.LOW_CONFIDENCE: "The photo could not be read with enough certainty.",
    R.ANALOG_DISPLAY: "The photo shows a dial, which is not read automatically.",
}


def evaluate(pack: TaskPack, evidence: list[tuple[int, Evidence]], ticket: Ticket, today: date,
             reused: set[str] = frozenset()) -> list[ClaimResult]:
    return [evaluate_claim(c, evidence, ticket, pack, today, reused) for c in pack.claims]


def outcome(results: list[ClaimResult]) -> CaseOutcome:
    states = {r.status for r in results} - {S.EXPERT_ONLY}
    if states & {S.CONTRADICTED, S.UNCLEAR}:
        return CaseOutcome.EXPERT_REVIEW
    if S.MISSING in states or not states:
        return CaseOutcome.INCOMPLETE
    return CaseOutcome.COMPLETE
