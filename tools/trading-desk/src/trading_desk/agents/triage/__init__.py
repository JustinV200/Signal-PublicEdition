"""Public API of trading_desk.agents.triage: Haiku flag triage (spec 7.5)."""

from trading_desk.agents.triage.apply import apply_cadence
from trading_desk.agents.triage.result import CadenceRequest, TriageResult
from trading_desk.agents.triage.triage import triage

__all__ = ["CadenceRequest", "TriageResult", "apply_cadence", "triage"]
