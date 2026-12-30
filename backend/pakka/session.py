"""One case from ticket to dossier. All state is rebuilt from the ledger, so a crash loses nothing."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from . import questions, speech
from .authority import REFUSAL, check_outbound, is_barred_question
from .engine import evaluate, outcome
from .ledger import Ledger
from .models import ClaimResult, ClaimStatus as S, Evidence, Observation, Ticket
from .pack import TaskPack

# Asking for something for the first time is not a failed try; asking for a correction is.
FIRST_ASKS = {"no_photo", "no_spoken_value", "reported_not_done"}

DONE_TEXT = {"hi-en": "Sab evidence mil gaya. File reviewer ke paas jayegi.",
             "en": "All the evidence is in. The file goes to the reviewer."}
OPEN_TEXT = {"hi-en": "Jo clear nahi hua, woh reviewer ke liye likh diya hai.",
             "en": "What is still unclear is noted for the reviewer."}


PHASE_AFTER = {"accept": "accepted", "return": "open", "take_over": "taken_over"}


class CaseClosed(ValueError):
    """The case is with the reviewer, so the worker can no longer change it."""


@dataclass(frozen=True)
class Reply:
    text: str
    asking_for: str | None
    reason: str | None
    refused: bool = False


class Case:
    def __init__(self, ledger: Ledger, pack: TaskPack, case_id: str):
        self.ledger, self.pack, self.id = ledger, pack, case_id
        opened = next((e for e in ledger.events(case_id) if e.type == "opened"), None)
        if opened is None:
            raise KeyError(f"no such case: {case_id}")
        if (opened.payload["pack"], opened.payload["version"]) != (pack.id, pack.version):
            raise ValueError("this case was opened with a different task pack version")
        self.ticket = Ticket.model_validate(opened.payload["ticket"])
        self.lang = opened.payload["lang"]
        self.today = datetime.fromisoformat(opened.at).date()

    @classmethod
    def open(cls, ledger: Ledger, pack: TaskPack, ticket: Ticket, lang: str = "hi-en") -> "Case":
        if ledger.events(ticket.id):
            raise ValueError(f"case {ticket.id} already exists")
        if lang not in questions.TEXT:
            raise ValueError(f"unsupported language: {lang}")
        ledger.append(ticket.id, "opened", {"pack": pack.id, "version": pack.version, "lang": lang,
                                            "ticket": ticket.model_dump(mode="json")})
        return cls(ledger, pack, ticket.id)

    # ---- state, always derived from the ledger ----
    def _evidence(self) -> list[tuple[int, Evidence]]:
        return [(e.seq, Evidence.model_validate(e.payload)) for e in self.ledger.events(self.id) if e.type == "evidence"]

    def results(self) -> list[ClaimResult]:
        ev = self._evidence()
        reused = {e.sha256 for _, e in ev if e.sha256 and self.ledger.photo_seen_elsewhere(e.sha256, self.id)}
        return evaluate(self.pack, ev, self.ticket, self.today, reused)

    def _asked(self) -> str | None:
        asks = [e for e in self.ledger.events(self.id) if e.type == "asked"]
        return asks[-1].payload["claim"] if asks else None

    def given_up(self) -> set[str]:
        """Claims the worker skipped, or that still need correcting after the allowed number of tries.

        If the last try brought a good new photo and only its spoken value is due, we still ask for it.
        """
        skipped, tries, waiting = set(), {}, None
        for e in self.ledger.events(self.id):
            if e.type == "skipped":
                skipped.add(e.payload["claim"])
            elif e.type == "asked":
                waiting = e.payload["claim"] if e.payload["reason"] not in FIRST_ASKS else None
            elif e.type == "evidence" and waiting:
                if any(o["claim_id"] == waiting for o in e.payload["observations"]):
                    tries[waiting] = tries.get(waiting, 0) + 1
                    waiting = None
        reason = {r.claim_id: r.reason.value for r in self.results()}
        return skipped | {c for c, n in tries.items()
                          if n >= self.pack.max_tries and reason[c] not in FIRST_ASKS}

    # ---- actions ----
    def start(self) -> Reply:
        return self._spoken(self._next())

    def _spoken(self, reply: Reply) -> Reply:
        self.ledger.append(self.id, "replied", {"text": reply.text, "refused": reply.refused})
        return reply

    def _must_be_open(self) -> None:
        if self.phase() != "open":
            raise CaseClosed(f"case {self.id} is {self.phase()}")

    def phase(self) -> str:
        phase = "open"
        for e in self.ledger.events(self.id):
            if e.type == "submitted":
                phase = "submitted"
            elif e.type == "reviewed":
                phase = PHASE_AFTER[e.payload["decision"]]
        return phase

    def has_evidence(self, evidence_id: str) -> bool:
        return any(e.type in ("evidence", "refused") and evidence_id in (e.payload.get("id"), e.payload.get("evidence_id"))
                   for e in self.ledger.events(self.id))

    # ---- words from a speech service wait here until the worker agrees with them ----
    def hold(self, text: str, evidence_id: str, reader: str) -> None:
        """Keeps what was heard. It is not evidence yet, and the rules never see it."""
        self._must_be_open()
        self.ledger.append(self.id, "heard", {"id": evidence_id, "text": text, "reader": reader})

    def drop(self, evidence_id: str) -> None:
        self._must_be_open()
        if any(h["id"] == evidence_id for h in self.pending()):
            self.ledger.append(self.id, "dropped", {"id": evidence_id})

    def held(self, evidence_id: str) -> dict | None:
        return next((e.payload for e in self.ledger.events(self.id) if e.type == "heard" and e.payload["id"] == evidence_id), None)

    def pending(self) -> list[dict]:
        events = self.ledger.events(self.id)
        gone = {e.payload.get("evidence_id") or e.payload.get("id") for e in events if e.type in ("evidence", "refused", "dropped")}
        return [{**e.payload, "numbers": [f"{r.value:g} {r.unit or ''}".strip() for r in speech.readings(e.payload["text"])]}
                for e in events if e.type == "heard" and e.payload["id"] not in gone]

    def submit(self) -> None:
        self._must_be_open()
        self.ledger.append(self.id, "submitted", {"outcome": outcome(self.results()).value})

    def review(self, decision: str, note: str, reviewer: str) -> None:
        if self.phase() != "submitted":
            raise CaseClosed("only a submitted case can be reviewed")
        if decision not in PHASE_AFTER:
            raise ValueError(f"unknown decision: {decision}")
        if decision != "accept" and not note.strip():
            raise ValueError("say why, so the worker knows what to do")
        self.ledger.append(self.id, "reviewed", {"decision": decision, "note": note.strip(), "reviewer": reviewer})

    def say(self, text: str, evidence_id: str, confidence: float = 1.0, reader: str | None = None,
            heard: str | None = None) -> Reply:
        self._must_be_open()
        heard = heard if heard and heard.strip() != text.strip() else None
        parts = speech.clauses(text)
        barred = [p for p in parts if is_barred_question(p, self.pack.barred_patterns)]
        rest = " ".join(p for p in parts if p not in barred)
        if barred:
            self.ledger.append(self.id, "refused", {"question": " ".join(barred), "evidence_id": evidence_id, "reader": reader,
                                                   "heard": heard})
            if rest:      # keep the report that came with the question
                self._record_speech(rest, text, evidence_id, confidence, reader, heard)
            follow = self._next()
            return self._spoken(Reply(check_outbound(f"{REFUSAL[self.lang]} {follow.text}"),
                                      follow.asking_for, follow.reason, True))
        self._record_speech(text, text, evidence_id, confidence, reader, heard)
        return self._spoken(self._next())

    def _record_speech(self, report: str, full: str, evidence_id: str, confidence: float, reader: str | None,
                       heard: str | None) -> None:
        ev = Evidence(id=evidence_id, source="speech", text=full, heard=heard, reader=reader,
                      observations=self._observe(report, confidence))
        self.ledger.append(self.id, "evidence", ev.model_dump(mode="json"))

    def photo(self, ev: Evidence) -> Reply:
        self._must_be_open()
        for o in ev.observations:
            self.pack.claim(o.claim_id)       # unknown claims are an error, not silently dropped
        self.ledger.append(self.id, "evidence", ev.model_dump(mode="json"))
        return self._spoken(self._next())

    def skip(self, claim_id: str, why: str) -> Reply:
        self._must_be_open()
        self.pack.claim(claim_id)
        self.ledger.append(self.id, "skipped", {"claim": claim_id, "why": why})
        return self._spoken(self._next())

    def _observe(self, text: str, confidence: float) -> list[Observation]:
        parsed, low, asked = speech.parse(text), text.lower(), self._asked()
        named = [c for c in self.pack.claims if any(k.lower() in low for k in c.keywords)]
        obs, readings = [], list(parsed.readings)
        measured = [c for c in self.pack.claims if c.kind == "measurement"]
        if not named and len(measured) == 1 and any(r.unit or r.value % 1 for r in readings):
            named = measured                   # a number with a unit or a point can only be the one reading in this job
        if not named and asked:
            named = [self.pack.claim(asked)]
        for c in named:
            if c.kind == "presence" and parsed.done is not None:
                obs.append(Observation(claim_id=c.id, visible=parsed.done, hedged=parsed.hedged,
                                       confidence=confidence, locator="transcript"))
            elif c.kind == "measurement" and readings:
                r = readings[-1]
                obs.append(Observation(claim_id=c.id, value=r.value, unit=r.unit, hedged=parsed.hedged,
                                       confidence=confidence, locator=f"transcript:{r.span}"))
        return obs

    def _next(self) -> Reply:
        results = self.results()
        target = questions.pick(self.pack, results, self.given_up())
        if target is None:
            done = all(r.status in (S.SUPPORTED, S.EXPERT_ONLY) for r in results)
            return Reply(check_outbound((DONE_TEXT if done else OPEN_TEXT)[self.lang]), None, None)
        text = check_outbound(questions.word(self.pack, target, self.lang))
        self.ledger.append(self.id, "asked", {"claim": target.claim_id, "reason": target.reason.value, "text": text})
        return Reply(text, target.claim_id, target.reason.value)

    # ---- output ----
    def current_ask(self) -> dict | None:
        """The open request, or None when nothing more is wanted."""
        target = questions.pick(self.pack, self.results(), self.given_up())
        if target is None:
            return None
        return {"claim": target.claim_id, "reason": target.reason.value,
                "text": questions.word(self.pack, target, self.lang)}

    def view(self) -> dict:
        """Everything a screen needs, in one read. Reading never changes the case."""
        results, events = self.results(), self.ledger.events(self.id)
        messages = []
        for e in events:
            p = e.payload
            if e.type == "replied":
                messages.append({"who": "copilot", "at": e.at, "text": p["text"], "refused": p["refused"]})
            elif e.type == "evidence" and p["source"] == "speech":
                messages.append({"who": "worker", "at": e.at, "text": p["text"], "id": p["id"]})
            elif e.type == "refused" and not any(m.get("id") == p["evidence_id"] for m in messages):
                if not any(x.type == "evidence" and x.payload["id"] == p["evidence_id"] for x in events):
                    messages.append({"who": "worker", "at": e.at, "text": p["question"], "id": p["evidence_id"]})
            elif e.type == "evidence":
                messages.append({"who": "worker", "at": e.at, "photo": p["id"],
                                 "claims": [o["claim_id"] for o in p["observations"]]})
            elif e.type == "skipped":
                messages.append({"who": "worker", "at": e.at, "skipped": p["claim"], "text": p["why"]})
            elif e.type == "reviewed":
                messages.append({"who": "reviewer", "at": e.at, "text": p["note"], "decision": p["decision"]})
        return {**self.dossier(), "phase": self.phase(), "lang": self.lang, "ask": self.current_ask(),
                "claims": [{**r.model_dump(mode="json"), "kind": self.pack.claim(r.claim_id).kind,
                            "name": self.pack.claim(r.claim_id).subject.get("en", r.statement)} for r in results],
                "messages": messages, "pending": self.pending() if self.phase() == "open" else [], "opened_at": events[0].at, "updated_at": events[-1].at}

    def dossier(self) -> dict:
        results, events = self.results(), self.ledger.events(self.id)
        refused = [e.payload["question"] for e in events if e.type == "refused"]
        return {
            "case": self.id, "ticket": self.ticket.model_dump(mode="json"),
            "task_pack": {"id": self.pack.id, "version": self.pack.version, "name": self.pack.name},
            "outcome": outcome(results).value,
            "notice": "This file reports whether the evidence is complete. It does not certify the work or its safety.",
            "open_items": [r.model_dump(mode="json") for r in results
                           if r.status not in (S.SUPPORTED, S.EXPERT_ONLY)],
            "simulated": any(e.payload.get("reader") == "simulated" for e in events if e.type == "evidence"),
            "demo_speech": any(e.payload.get("reader") == "demo" for e in events if e.type in ("evidence", "refused")),
            "for_expert": [r.statement for r in results if r.status is S.EXPERT_ONLY],
            "questions_refused": refused,
            "supported": [r.model_dump(mode="json") for r in results if r.status is S.SUPPORTED],
            "past_disagreements": [e.payload for e in events
                                   if e.type == "asked" and e.payload["reason"] in
                                   ("speech_photo_disagree", "ticket_mismatch", "out_of_limit")],
            "reviews": [{**e.payload, "at": e.at} for e in events if e.type == "reviewed"],
            "evidence": [e.payload for e in events if e.type == "evidence"],
            "ledger": {"entries": len(events), "last_hash": events[-1].hash, "intact": self.ledger.verify(self.id)},
        }
