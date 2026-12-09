"""TriageResult and CadenceRequest: what one Haiku triage batch hands back to the daemon."""

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class CadenceRequest:
    """A request to stream `symbol` until `until` (already checked and clamped by code)."""

    symbol: str
    until: datetime


@dataclass(frozen=True)
class TriageResult:
    """The outcome of one batch.

    Attributes:
        escalate: True when the Opus decider should look now.
        reasons: Why (the model's reason, or a code-written fallback note).
        cadence: Symbol adds to apply to the Watcher.
        kg_writes: Short takeaways for the knowledge graph (M2; the daemon logs them for now).
        is_fallback: The model call failed and this is code's fallback, not a model answer
            (so it doesn't prove the Claude allowance is back).
    """

    escalate: bool = False
    reasons: tuple[str, ...] = ()
    cadence: tuple[CadenceRequest, ...] = ()
    kg_writes: tuple[str, ...] = ()
    is_fallback: bool = False
