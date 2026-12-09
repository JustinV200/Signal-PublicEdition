"""LegOutcome: what happened to one leg of a placed (or resumed) proposal."""

from dataclasses import dataclass
from typing import Any

from trading_desk.guards import Decision


@dataclass(frozen=True)
class LegOutcome:
    """What happened to one leg.

    Attributes:
        role: "close" or "open".
        decision: check_order's Decision (None if the leg failed before the check).
        order: Alpaca's order JSON when sent, else None.
        needs_code_watch: Sent without a bracket: watch its stop and target in code.
        error: Why it wasn't sent (bad input, or Alpaca refused it); None when sent or
            rejected by the guards (see decision.reasons).
    """

    role: str
    decision: Decision | None = None
    order: dict[str, Any] | None = None
    needs_code_watch: bool = False
    error: str | None = None

    @property
    def is_sent(self) -> bool:
        """True when Alpaca has the order."""
        return self.order is not None
