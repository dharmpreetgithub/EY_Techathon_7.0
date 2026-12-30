"""Task packs: everything specific to one job lives in a YAML file, not in code."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, model_validator

from .models import Strict


class Rule(Strict):
    unit: str | None = None
    max: float | None = None
    min: float | None = None
    tolerance: float = 0.0
    max_age_days: int | None = None


class ClaimSpec(Strict):
    id: str
    statement: str
    kind: Literal["presence", "measurement", "identity", "date", "expert_only"]
    priority: int = 5                       # 1 is most important
    needs_speech: bool = False              # spoken value must also be given and agree
    ticket_field: str | None = None         # identity claims compare with this
    rule: Rule | None = None
    keywords: list[str] = []
    ask: dict[str, str] = {}                # language -> how to ask for this proof
    subject: dict[str, str] = {}            # language -> short name used in sentences

    @model_validator(mode="after")
    def coherent(self):
        if self.kind == "identity" and not self.ticket_field:
            raise ValueError(f"{self.id}: identity claims need ticket_field")
        if self.kind == "measurement" and (not self.rule or not self.rule.unit):
            raise ValueError(f"{self.id}: measurement claims need a rule with a unit")
        if self.kind == "date" and (not self.rule or not self.rule.max_age_days):
            raise ValueError(f"{self.id}: date claims need rule.max_age_days")
        if self.kind != "expert_only" and not {"hi-en", "en"} <= self.ask.keys():
            raise ValueError(f"{self.id}: needs an 'ask' in hi-en and en")
        return self


class TaskPack(Strict):
    id: str
    version: str
    name: str
    source_note: str
    min_confidence: float = Field(default=0.75, ge=0, le=1)
    site_radius_m: float = 200
    max_tries: int = 2
    claims: list[ClaimSpec]
    barred_patterns: list[str] = []

    @model_validator(mode="after")
    def valid(self):
        ids = [c.id for c in self.claims]
        if len(ids) != len(set(ids)):
            raise ValueError("claim ids must be unique")
        for p in self.barred_patterns:
            re.compile(p)
        return self

    def vocabulary(self) -> list[str]:
        """Words to help speech recognition. Never the expected value, which would lean the result."""
        return sorted({k for c in self.claims for k in c.keywords if k.isascii()})

    def claim(self, claim_id: str) -> ClaimSpec:
        for c in self.claims:
            if c.id == claim_id:
                return c
        raise KeyError(claim_id)


def load_pack(path: str | Path) -> TaskPack:
    return TaskPack.model_validate(yaml.safe_load(Path(path).read_text(encoding="utf-8")))
