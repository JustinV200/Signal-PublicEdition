"""The earnings entry block: no new agent entry into a stock that reports earnings soon.

A report can gap a stock past any stop, so an agent trade in a stock (or an option on
one) reporting within the earnings window (trading_desk.fundamentals) may only close
what's held, unless the decider set through_earnings to say it means to hold through the
report. Code-made core orders never come through here (rebalance places its own), and
closes always go: a blocked trade is sent close-only, and refused only when it can't be
(a dollar-sized order) or had nothing to close.
"""

from collections.abc import Collection
from dataclasses import replace

from trading_desk.agents.decider import ProposedTrade
from trading_desk.broker import (
    NOTHING_TO_CLOSE,
    OPEN,
    LegOutcome,
    Proposal,
    symbol_key,
    underlying,
)
from trading_desk.fundamentals import EARNINGS_WINDOW_DAYS
from trading_desk.guards import REJECT, Decision, Reason

# Guard reason for an entry blocked by an upcoming earnings report.
EARNINGS_SOON = "earnings_soon"


def gate_earnings(
    trade: ProposedTrade, proposal: Proposal, reporting: Collection[str]
) -> Proposal | None:
    """The proposal as it may go.

    Args:
        trade: The decider's trade (for its through_earnings acknowledgement).
        proposal: Its proposal after the core check.
        reporting: Upper-case stocks reporting within the earnings window.

    Returns:
        proposal unchanged when not blocked; close-only when blocked and sized in qty;
        None when blocked and sized in dollars (a notional order can only open).
    """
    if trade.through_earnings or proposal.close_only:
        return proposal
    if symbol_key(underlying(proposal.symbol)) not in reporting:
        return proposal
    return replace(proposal, close_only=True) if proposal.qty is not None else None


def blocked_outcome(symbol: str) -> LegOutcome:
    """The refused entry's outcome, with the reason the decision log shows."""
    reason = Reason(
        EARNINGS_SOON,
        f"{symbol} reports earnings within {EARNINGS_WINDOW_DAYS} trading days; set "
        "through_earnings to enter anyway",
    )
    return LegOutcome(OPEN, Decision(REJECT, reasons=(reason,)))


def explain_blocked(symbol: str, outcomes: tuple[LegOutcome, ...]) -> tuple[LegOutcome, ...]:
    """outcomes of a blocked trade sent close-only: "nothing held to close" means the
    trade was an entry, so it reads as the earnings block instead."""
    if len(outcomes) == 1 and outcomes[0].error == NOTHING_TO_CLOSE:
        return (blocked_outcome(symbol),)
    return outcomes
