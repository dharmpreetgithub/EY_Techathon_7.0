"""Photo readers turn an image into observations. The engine does not care which one is used.

Only two exist so far. A vision model will be a third, added once it can be tested on real photos.
"""
from __future__ import annotations

from .models import Observation
from .pack import ClaimSpec


class NoReader:
    """Keeps the photo but reads nothing, so its claim stays unclear until a person looks."""
    name = "none"

    def read(self, data: bytes, spec: ClaimSpec, simulated: dict | None) -> Observation:
        return Observation(claim_id=spec.id, confidence=0.0, locator="photo:whole")


class SimulatedReader:
    """For demonstrations: a person types what a reader would report. Always labelled as simulated."""
    name = "simulated"

    def read(self, data: bytes, spec: ClaimSpec, simulated: dict | None) -> Observation:
        if not simulated:
            return NoReader().read(data, spec, None)
        allowed = {k: simulated[k] for k in ("visible", "value", "unit", "display", "confidence") if k in simulated}
        return Observation(claim_id=spec.id, locator="photo:whole", **allowed)


READERS = {r.name: r for r in (NoReader, SimulatedReader)}
