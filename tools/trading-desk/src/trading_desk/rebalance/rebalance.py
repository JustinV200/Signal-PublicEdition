"""rebalance_core: one book's core rebalance against Alpaca (blocking; desk.db worker thread).

A whole-book snapshot (the core counts as the book's) feeds plan_core, which picks the
orders within the pot cap and the account's cash; each goes through broker.place
(guards, client_order_id, orders_log and trades rows, the trade written with source
"core" before the send) like any other. Order statuses are read back before every
ledger, so a core buy that already filled counts as a position only, not also as a
pending entry. A symbol dropped from the configured core but still held under an open
core trade gets a target of 0, so it is sold in full.
"""

from collections.abc import Callable
from datetime import date
from decimal import Decimal

from trading_desk.broker import (
    BookBroker,
    BookLedger,
    LegOutcome,
    Proposal,
    core_trade_symbols,
    managed_core,
    place,
    refresh_order_statuses,
    snapshot,
    symbol_key,
)
from trading_desk.rebalance.plan import plan_core


def rebalance_core(
    broker: BookBroker, ledger_for: Callable[[], BookLedger], day: date
) -> tuple[tuple[Proposal, tuple[LegOutcome, ...]], ...]:
    """Bring the book's core back within its drift band.

    Only code-managed symbols (broker.managed_core) are traded: a core symbol with an open
    agent trade isn't core until that trade closes, so the core never buys into or trims
    an agent's position.

    Args:
        broker: The book's handle.
        ledger_for: Builds a fresh ledger from desk.db. Called once per order, after the
            book's order statuses are read back, so a buy just sent counts once (pending
            or held) against the next one's pot cap.
        day: The ET trading day (in each proposal_id: a re-run the same day resumes its
            orders instead of sending more).

    Returns:
        (proposal, its leg outcomes) per order tried; empty with nothing to manage or no
        drift.

    Raises:
        BrokerError: The account or an order status couldn't be read (retry later).
    """

    def fresh_ledger() -> BookLedger:
        refresh_order_statuses(broker, broker.book_id())
        return ledger_for()

    ledger = fresh_ledger()
    targets = _targets(broker, ledger)
    if not targets:
        return ()
    account = snapshot(broker, ledger, is_whole_book=True)
    if account.is_trading_blocked:
        return ()
    return tuple(
        (proposal, place(broker, proposal, fresh_ledger()))
        for proposal in plan_core(targets, account, day)
    )


def _targets(broker: BookBroker, ledger: BookLedger) -> dict[str, Decimal]:
    """Symbol -> target USD for every code-managed symbol: config weights of the book
    value, and 0 for one dropped from the config but still under an open core trade."""
    managed = managed_core(broker.db, broker.book_id(), broker.book.core)
    configured = broker.book.core_targets(ledger.book_value)
    keys = {symbol_key(symbol) for symbol in configured}
    dropped = {s: Decimal(0) for s in core_trade_symbols(broker.db, broker.book_id())}
    every = configured | {s: t for s, t in sorted(dropped.items()) if symbol_key(s) not in keys}
    return {s: t for s, t in every.items() if symbol_key(s) in managed}
