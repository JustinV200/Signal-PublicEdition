"""run_usage_out: close every open trade whose stored usage-out action is sell (spec 7.11).

Hold trades are left alone (their bracket or code watch carries on). Every run, for each
sell trade that isn't done:
1. Its open orders (an unfilled entry, its bracket legs) are canceled, and what it holds
   is read from Alpaca's fills (entry_orders.py). Nothing is sent until a run cancels
   nothing and all of its orders are final (Alpaca cancels asynchronously). Positions
   are read after the cancels.
2. The close size is recomputed: what the trade holds, capped at what the account holds
   its way. Nothing left means the trade is done.
3. The close is a close-only Proposal with the id f"usage-out-{trade_id}-{attempt}", so
   its client_order_id is fixed: a re-run (after a crash too) resumes that order by id
   instead of sending another, and close-only means the broker can never open a
   position with it, whatever the positions do in between.
4. The trade is done once the close order filled. A close that ended canceled, expired
   or rejected moves to the next attempt (a fresh id) and is sent again at once; if
   that one is dead too, the action carries the status as its error.
"""

import logging
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

from trading_desk.agents.execution.entry_orders import EntryState, settle_entry
from trading_desk.agents.execution.journal import mark_done, next_attempt, pending_sells
from trading_desk.broker import (
    BookBroker,
    BookLedger,
    BrokerError,
    LegOutcome,
    Proposal,
    place,
    signed_qty,
    symbol_key,
)

logger = logging.getLogger(__name__)

# The opposite side closes: a long (buy) trade is sold, a short (sell) trade bought back.
CLOSING_SIDE = {"buy": "sell", "sell": "buy"}
PROPOSAL_PREFIX = "usage-out-"
FILLED = "filled"
# A close order in one of these will never fill; the next attempt sends a new one.
DEAD_STATUSES = ("canceled", "expired", "rejected")
CANCELED_WAIT = "has orders still live at Alpaca; checked again on the next run"


@dataclass(frozen=True)
class UsageOutAction:
    """What happened to one sell trade this run.

    Attributes:
        trade_id, symbol: The trade.
        qty: The close size sent or resumed (None when nothing was sent).
        outcomes: The broker's leg outcomes (empty if not sent).
        error: Why it isn't closed yet; it is retried on the next run.
        is_done: The trade is closed (its close filled, or nothing of it is held).
    """

    trade_id: int
    symbol: str
    qty: Decimal | None
    outcomes: tuple[LegOutcome, ...] = ()
    error: str | None = None
    is_done: bool = False

    @property
    def is_sent(self) -> bool:
        """True when Alpaca has the close order."""
        return any(outcome.is_sent for outcome in self.outcomes)


@dataclass
class _Run:
    """One run's shared state: the broker, the ledger builder and what's held per symbol
    (signed, shrunk by each close sent so two trades can't close the same shares)."""

    broker: BookBroker
    ledger_for: Callable[[], BookLedger]
    held: dict[str, Decimal]


def run_usage_out(
    broker: BookBroker, ledger_for: Callable[[], BookLedger]
) -> tuple[UsageOutAction, ...]:
    """Close the book's open sell-on-usage-out trades. Safe to call again any number of
    times; call it again until every action is done (a close may still be filling).

    Args:
        broker: The book's handle.
        ledger_for: Builds the book's ledger from desk.db (called once per close).

    Returns:
        One action per sell trade not yet done, for the caller to text.

    Raises:
        BrokerApiError, BrokerError: Positions couldn't be read (nothing sent; retry later).
            A broker error on one trade is reported in its action, not raised.
    """
    rows = pending_sells(broker.db, broker.book_id())
    if not rows:
        return ()
    entries = {row["id"]: _settle(broker, row) for row in rows}
    run = _Run(broker, ledger_for, _held_quantities(broker))
    return tuple(_close_one(run, row, entries[row["id"]]) for row in rows)


def _settle(broker: BookBroker, row: sqlite3.Row) -> EntryState | str:
    """settle_entry, with a broker error as the reason text instead."""
    try:
        return settle_entry(broker, row)
    except BrokerError as error:
        return f"couldn't cancel or read its orders: {error}"


def _close_one(run: _Run, row: sqlite3.Row, entry: EntryState | str) -> UsageOutAction:
    """Send (or resume) one trade's close; marks it done when there's nothing left."""
    trade_id, symbol = row["id"], row["symbol"]
    if isinstance(entry, str):
        return UsageOutAction(trade_id, symbol, None, error=entry)
    if not entry.is_settled:
        return UsageOutAction(trade_id, symbol, None, error=CANCELED_WAIT)
    key = symbol_key(symbol)
    held = run.held.get(key, Decimal(0))
    # TODO: with two trades in one symbol, a close that partly filled and then died is
    # resent at the trade's full entry fill (capped at what the account holds), so it can
    # take some of the other trade's shares (never opens a position: it's close-only).
    # Fix: subtract the filled_qty of this trade's earlier usage-out-<trade_id>-<n> closes.
    qty = min(entry.held_qty, held if row["side"] == "buy" else -held)
    if qty <= 0:
        mark_done(run.broker.db, trade_id)
        return UsageOutAction(trade_id, symbol, None, is_done=True)
    run.held[key] = held - (qty if row["side"] == "buy" else -qty)
    try:
        outcomes = _send(run, row, qty)
    except BrokerError as error:
        return UsageOutAction(trade_id, symbol, qty, error=str(error))
    status = _status(outcomes)
    if status == FILLED:
        mark_done(run.broker.db, trade_id)
        return UsageOutAction(trade_id, symbol, qty, outcomes, is_done=True)
    error = _close_error(status, outcomes)
    if error:
        logger.error("usage-out close of trade %s failed: %s", trade_id, error)
    return UsageOutAction(trade_id, symbol, qty, outcomes, error)


def _send(run: _Run, row: sqlite3.Row, qty: Decimal) -> tuple[LegOutcome, ...]:
    """place() the current attempt (it resumes an order already sent under its id); one
    that ended dead at Alpaca is replaced by the next attempt, sent at once."""
    proposal = _closing_proposal(row, row["usage_out_attempt"], qty)
    outcomes = place(run.broker, proposal, run.ledger_for())
    if _status(outcomes) not in DEAD_STATUSES:
        return outcomes
    attempt = next_attempt(run.broker.db, row["id"])
    return place(run.broker, _closing_proposal(row, attempt, qty), run.ledger_for())


def _close_error(status: str | None, outcomes: tuple[LegOutcome, ...]) -> str | None:
    """Why the close isn't working: not sent, or its replacement ended dead too (the next
    run sends another attempt). None while Alpaca is working it."""
    if status is None:
        return "; ".join(_why_not_sent(o) for o in outcomes)
    if status in DEAD_STATUSES:
        return f"close order {status} at Alpaca; the next run sends a new one"
    return None


def _status(outcomes: tuple[LegOutcome, ...]) -> str | None:
    """Alpaca's status of the close order, or None if it wasn't sent."""
    sent = [outcome.order for outcome in outcomes if outcome.order is not None]
    return str(sent[-1].get("status", "")) if sent else None


def _why_not_sent(outcome: LegOutcome) -> str:
    """The broker's error, else the guards' reasons."""
    if outcome.error:
        return outcome.error
    reasons = outcome.decision.reasons if outcome.decision else ()
    return ", ".join(reason.message for reason in reasons) or "not sent"


def _closing_proposal(row: sqlite3.Row, attempt: int, qty: Decimal) -> Proposal:
    """A close-only market order with the attempt's fixed id; the thesis exits fill the
    required stop/target (a close gets no bracket, so they aren't sent)."""
    return Proposal(
        proposal_id=f"{PROPOSAL_PREFIX}{row['id']}-{attempt}",
        symbol=row["symbol"],
        asset_class=row["instrument"],
        side=CLOSING_SIDE[row["side"]],
        stop=Decimal(row["stop"]),
        target=Decimal(row["target"]),
        qty=qty,
        close_only=True,
    )


def _held_quantities(broker: BookBroker) -> dict[str, Decimal]:
    """Signed quantity held per symbol_key (negative = short), from Alpaca.

    Raises:
        BrokerError: A position has no usable symbol or qty.
    """
    held: dict[str, Decimal] = {}
    for position in broker.call(broker.api.get_positions):
        if not isinstance(position.get("symbol"), str):
            raise BrokerError(f"alpaca position without a symbol: {position!r}")
        key = symbol_key(position["symbol"])
        held[key] = held.get(key, Decimal(0)) + signed_qty(position)
    return held
