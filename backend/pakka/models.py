"""Data shapes shared by the engine. Anything entering the system is validated here."""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClaimStatus(str, Enum):
    SUPPORTED = "supported"
    CONTRADICTED = "contradicted"
    MISSING = "missing"
    UNCLEAR = "unclear"
    EXPERT_ONLY = "expert_only"


class CaseOutcome(str, Enum):
    COMPLETE = "evidence_complete"
    INCOMPLETE = "evidence_incomplete"
    EXPERT_REVIEW = "needs_expert_review"


class Reason(str, Enum):
    OK = "ok"
    NO_PHOTO = "no_photo"
    NO_SPOKEN_VALUE = "no_spoken_value"
    BLURRED = "blurred"
    DARK = "dark"
    STALE = "stale"
    NO_TIME = "no_time"
    REUSED = "reused"
    NOT_NEW = "not_new"
    OFF_SITE = "off_site"
    WRONG_SUBJECT = "wrong_subject"
    LOW_CONFIDENCE = "low_confidence"
    ANALOG_DISPLAY = "analog_display"
    HEDGED = "hedged"
    NO_VALUE = "no_value"
    UNIT_MISMATCH = "unit_mismatch"
    SPEECH_PHOTO_DISAGREE = "speech_photo_disagree"
    TICKET_MISMATCH = "ticket_mismatch"
    LOOKALIKE_CHARS = "lookalike_chars"
    NOT_REFRESHED = "not_refreshed"
    OUT_OF_LIMIT = "out_of_limit"
    REPORTED_NOT_DONE = "reported_not_done"
    EXPERT = "expert"


class Observation(Strict):
    """One thing one source says about one claim. `locator` points into the source."""
    claim_id: str
    visible: bool | None = None
    value: float | str | None = None
    unit: str | None = None
    display: Literal["digital", "analog"] | None = None
    confidence: float = Field(default=1.0, ge=0, le=1)
    hedged: bool = False
    locator: str = Field(min_length=1)


class Evidence(Strict):
    id: str
    source: Literal["photo", "speech"]
    captured_at: datetime | None = None
    sha256: str | None = None
    lat: float | None = None
    lon: float | None = None
    issues: list[Literal["blurred", "dark"]] = []
    text: str | None = None
    heard: str | None = None      # what the speech service wrote, when the worker corrected it
    reader: str | None = None     # what produced the observations, e.g. "simulated"
    observations: list[Observation] = []

    @model_validator(mode="after")
    def photo_has_hash(self):
        if self.source == "photo" and not self.sha256:
            raise ValueError("a photo needs its file hash")
        return self


class Ticket(Strict):
    id: str
    assigned_at: datetime
    title: str
    lat: float | None = None
    lon: float | None = None
    fields: dict[str, str] = {}


class ClaimResult(Strict):
    claim_id: str
    statement: str
    status: ClaimStatus
    reason: Reason
    explanation: str
    value: float | str | None = None
    unit: str | None = None
    evidence: list[str] = []        # "evidence_id#locator"
    details: dict[str, str] = {}
