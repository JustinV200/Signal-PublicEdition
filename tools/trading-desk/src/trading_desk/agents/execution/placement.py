"""place_approved: send reviewed trades through broker.place, journal their theses, log orders.

Each trade goes through the broker's guarded place(); whenever its opening leg got a trades
row (accepted, refused, or the answer lost), the thesis and usage-out action are stored
with it, so the usage-out executor always knows what to do with whatever did land. Every
leg tried, sent or not, goes in the decision log under the decider call that proposed it
(spec 7.14). Limit trips are collected for the caller to text; nothing is texted here.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from trading_desk.agents.decider import ProposedTrade
from trading_desk.agents.execution.journal import store_thesis
from trading_desk.agents.runtime import AgentError, DecisionLog
from trading_desk.broker import (
    OPEN,
    BookBroker,
    BookLedger,
    BrokerError,
    LegOutcome,
    Proposal,
    client_order_id,
    managed_core,
    place,
    symbol_key,
)
from trading_desk.guards import REJECT, Decision, LimitTrip, Reason

logger = logging.getLogger(__name__)

# Guard reason for an agent trade in one of the book's core symbols.
CORE_SYMBOL = "core_symbol"


@dataclass(frozen=True)
class PlacementReport:
    """What placing a batch did.

    Attributes:
        results: (trade, its leg outcomes) in order; outcomes are empty if the account
            couldn't be read.
        errors: One line per trade the broker couldn't attempt.
        trips: Hard limits tripped, one per limit (text the owner once each).
        halt_book: The drawdown limit tripped; the caller sets the book's halted flag.
    """

    results: tuple[tuple[ProposedTrade, tuple[LegOutcome, ...]], ...]
    errors: tuple[str, ...]
    trips: tuple[LimitTrip, ...]
    halt_book: bool


def place_approved(
    broker: BookBroker,
    trades: tuple[ProposedTrade, ...],
    ledger_for: Callable[[], BookLedger],
    log: DecisionLog,
    packet_id: str,
) -> PlacementReport:
    """Place each approved trade, store theses, and log the orders per decider call.

    Args:
        broker: The book's handle.
        trades: ReviewedBatch.approved.
        ledger_for: Builds the book's ledger from desk.db. Called once per trade, so the
            pending cost of the trades just sent counts against the next one's pot cap.
        log: The decision log.
        packet_id: The decision packet's id.

    Returns:
        The report. Broker errors, and any unexpected error on one trade, are caught per
        trade and reported, so one bad trade never skips the rest or the decision log.

    Raises:
        AgentError: Never expected here; passed through untouched (it's control flow,
            e.g. UsageExhausted), after the orders already tried are logged.
    """
    results, errors, entries = [], [], {}
    trips: dict[str, LimitTrip] = {}
    try:
        for trade in trades:
            outcomes, error = _place_one(broker, trade, ledger_for)
            if error:
                errors.append(error)
            results.append((trade, outcomes))
            _journal(broker, trade)
            entries.setdefault(trade.call_id, []).extend(_log_entry(trade, o) for o in outcomes)
            trips |= {t.limit: t for o in outcomes if o.decision for t in o.decision.trips}
    finally:
        for call_id, orders in entries.items():
            log.log_orders(call_id, packet_id, orders)
    halt = any(o.decision and o.decision.halt_book for _, outs in results for o in outs)
    return PlacementReport(tuple(results), tuple(errors), tuple(trips.values()), halt)


def _place_one(
    broker: BookBroker, trade: ProposedTrade, ledger_for: Callable[[], BookLedger]
) -> tuple[tuple[LegOutcome, ...], str | None]:
    """place() one trade: (its outcomes, None), or on a failure (one outcome carrying the
    error, the report's error line)."""
    label = f"{trade.proposal.proposal_id} ({trade.proposal.symbol})"
    proposal = _outside_core(broker, trade.proposal)
    if proposal is None:
        reason = Reason(CORE_SYMBOL, f"{trade.proposal.symbol} is a core holding, managed by code")
        return (LegOutcome(OPEN, Decision(REJECT, reasons=(reason,))),), None
    try:
        return place(broker, proposal, ledger_for()), None
    except BrokerError as error:
        # The account couldn't be read: nothing was sent for this trade.
        why = str(error)
    except AgentError:
        raise
    except Exception as error:
        # A bug (e.g. arithmetic on a bad number) must not skip the other trades or the
        # log of what was already sent; it's logged with its traceback and reported.
        logger.exception("placing %s failed unexpectedly", label)
        why = f"unexpected {type(error).__name__}: {error}"
    return (LegOutcome(OPEN, error=why),), f"{label}: {why}"


def _outside_core(broker: BookBroker, proposal: Proposal) -> Proposal | None:
    """The proposal as it may go, or None when it would touch the book's core.

    The core is code's (rebalance package): an agent never trades a code-managed core
    symbol (broker.managed_core, which also holds symbols dropped from the config and not
    sold yet). A configured core symbol with the agent's own open trade isn't core yet (the
    rebalancer leaves it, so all of it is the agent's), so the agent may close that: sent
    close-only, it can't open.
    """
    key = symbol_key(proposal.symbol)
    if key in managed_core(broker.db, broker.book_id(), broker.book.core):
        return None
    if key not in {symbol_key(symbol) for symbol in broker.book.core}:
        return proposal
    return replace(proposal, close_only=True) if proposal.qty is not None else None


def _journal(broker: BookBroker, trade: ProposedTrade) -> None:
    """Store the thesis on the trade the opening leg created, whatever its outcome: a
    refused leg or a lost answer still has a trades row (the usage-out executor reads
    Alpaca to see whether it holds anything). No trades row means no opening leg was
    recorded (guards rejected it, or it was only a close): nothing to store."""
    cid = client_order_id(broker.book.name, trade.proposal.proposal_id, OPEN)
    store_thesis(broker.db, cid, trade.thesis, trade.source)


def _log_entry(trade: ProposedTrade, outcome: LegOutcome) -> dict[str, Any]:
    """One leg for the decision log: what was asked, what the guards and Alpaca said."""
    proposal, order, decision = trade.proposal, outcome.order or {}, outcome.decision
    return {
        "proposal_id": proposal.proposal_id,
        "symbol": proposal.symbol,
        "side": proposal.side,
        "role": outcome.role,
        "client_order_id": order.get("client_order_id"),
        "alpaca_order_id": order.get("id"),
        "status": order.get("status", "not_sent"),
        "qty": order.get("qty"),
        "notional": order.get("notional"),
        "guard": decision.action if decision else None,
        "reasons": [reason.message for reason in decision.reasons] if decision else [],
        "error": outcome.error,
        "usage_out": trade.thesis.usage_out,
    }
