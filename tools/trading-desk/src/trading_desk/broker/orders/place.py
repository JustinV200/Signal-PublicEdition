"""place: send one Proposal to Alpaca, every leg through check_order first.

Flow: notional limit orders sized in units -> fresh snapshot and quote -> cost priced in code
(never the model's figure) -> legs from Alpaca's positions -> per leg: OrderIntent,
check_order (allow, clip to new_size, or reject), request body, DB rows written, then send.
A leg the guards reject, or one that can't be built or priced, is never sent. A duplicate
client_order_id answer means an earlier try got through, so the existing order is fetched
and used.
"""

from dataclasses import replace
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from trading_desk.broker.agent_trades import CORE_SOURCE
from trading_desk.broker.orders.legs import CLOSE, OPEN, Leg, split_legs
from trading_desk.broker.orders.limit_size import as_qty_limit
from trading_desk.broker.orders.order_body import build_order_body
from trading_desk.broker.orders.outcome import LegOutcome
from trading_desk.broker.orders.pricing import unit_cost
from trading_desk.broker.orders.proposal import Proposal
from trading_desk.broker.orders.resume import resume
from trading_desk.broker.orders.status import (
    client_order_id,
    record_answer,
    record_failure,
    record_pending,
    recorded_legs,
    size_text,
)
from trading_desk.broker.session import BookBroker
from trading_desk.broker.snapshot import BookLedger, snapshot
from trading_desk.broker.transport.errors import BrokerApiError, BrokerError, BrokerNetworkError
from trading_desk.guards import CLIP, BookState, OrderIntent, check_order

NOTHING_TO_CLOSE = "close-only order: nothing held to close, nothing sent"


def place(broker: BookBroker, proposal: Proposal, ledger: BookLedger) -> tuple[LegOutcome, ...]:
    """Send a proposal: a capped close and/or an opening order, each guarded.

    A failed leg stops the rest (an opening excess is never sent after its close failed).
    A close-only proposal never opens anything: its excess is dropped, and with nothing
    held it sends nothing (one outcome with NOTHING_TO_CLOSE as its error).
    A proposal already placed (any of its legs recorded and not failed) is resumed, never
    split again: after a close fills the position is gone, and a re-split would turn the
    retry into a fresh short. Trading blocked on the account means nothing is sent.
    The caller texts the owner once per decision trip and sets the halted flag on
    decision.halt_book.

    Args:
        broker: The book's handle.
        proposal: The decider's order.
        ledger: The book's DB-side values for the guard snapshot.

    Returns:
        One outcome per leg tried, in order.

    Raises:
        BrokerApiError, BrokerError: The account snapshot couldn't be read (nothing sent).
            A missing quote is an outcome error instead (nothing sent).
    """
    cids = [client_order_id(broker.book.name, proposal.proposal_id, role) for role in (CLOSE, OPEN)]
    recorded = recorded_legs(broker.db, cids)
    if recorded:
        return resume(broker, proposal, recorded)
    try:
        proposal = as_qty_limit(proposal)
    except ValueError as error:
        return (LegOutcome(OPEN, error=str(error)),)
    # Agent trades are guarded against the active sleeve; a core order against the whole book.
    account = snapshot(broker, ledger, is_whole_book=proposal.is_core)
    if account.is_trading_blocked:
        return (LegOutcome(OPEN, error="Alpaca has blocked trading on this account"),)
    try:
        legs = split_legs(proposal, account.positions, _unit_cost(broker, proposal))
    except (ValueError, BrokerError) as error:
        return (LegOutcome(OPEN, error=str(error)),)
    if not legs:
        # Only a close-only proposal splits into nothing: there was nothing held to close.
        return (LegOutcome(CLOSE, error=NOTHING_TO_CLOSE),)
    state = account.state
    outcomes: list[LegOutcome] = []
    for leg in legs:
        outcome = _place_leg(broker, proposal, leg, state)
        outcomes.append(outcome)
        if not outcome.is_sent:
            break
        state = replace(state, orders_last_hour=state.orders_last_hour + 1)
    return tuple(outcomes)


def _place_leg(broker: BookBroker, proposal: Proposal, leg: Leg, state: BookState) -> LegOutcome:
    """Guard, build, record and send one leg."""
    try:
        decision = check_order(_intent(broker, proposal, leg), state, broker.settings)
    except ValueError as error:
        # Invalid guard input is a caller bug: never send, report it.
        return LegOutcome(leg.role, error=f"invalid order: {error}")
    if not decision.is_sendable:
        return LegOutcome(leg.role, decision)
    if decision.action == CLIP and decision.new_size is not None:
        leg = leg.resized(decision.new_size)
    cid = client_order_id(broker.book.name, proposal.proposal_id, leg.role)
    try:
        request = build_order_body(proposal, leg, cid)
    except ValueError as error:
        return LegOutcome(leg.role, decision, error=str(error))
    row = {
        "book_id": broker.book_id(),
        "client_order_id": cid,
        "symbol": proposal.symbol,
        "instrument": proposal.asset_class,
        "side": leg.alpaca_side,
        "qty": size_text(leg.qty, leg.notional),
        "est_cost": format(leg.est_cost, "f"),
        # A core order's trade is tagged as it's written, never after the send.
        **({"source": CORE_SOURCE} if proposal.is_core else {}),
    }
    record_pending(broker.db, row, leg.is_opening)
    try:
        order = _submit(broker, request.body, cid)
    except BrokerNetworkError as error:
        # It may have landed: leave the row pending so a retry resumes it by id.
        return LegOutcome(leg.role, decision, error=str(error))
    except BrokerApiError as error:
        record_failure(broker.db, cid)
        return LegOutcome(leg.role, decision, error=str(error))
    record_answer(broker.db, cid, order)
    return LegOutcome(leg.role, decision, order, request.needs_code_watch)


def _submit(broker: BookBroker, body: dict[str, Any], cid: str) -> dict[str, Any]:
    """POST the order; a duplicate-id refusal means it's already there, so fetch it."""
    try:
        return broker.call(lambda: broker.api.submit_order(body))
    except BrokerApiError as error:
        if not error.is_duplicate_order:
            raise
    return broker.call(lambda: broker.api.get_order_by_client_id(cid))


def _unit_cost(broker: BookBroker, proposal: Proposal) -> Decimal | None:
    """One unit's cost from a live quote (notional orders don't need one)."""
    if proposal.notional is not None:
        return None
    quote = broker.quotes.latest(proposal.symbol, proposal.asset_class)
    return unit_cost(proposal, quote, datetime.now(UTC))


def _intent(broker: BookBroker, proposal: Proposal, leg: Leg) -> OrderIntent:
    """The guards' view of a leg (is_opening and side come from the leg, not the model)."""
    return OrderIntent(
        book=broker.book.name,
        symbol=proposal.symbol,
        asset_class=proposal.asset_class,
        side=leg.side,
        is_opening=leg.is_opening,
        est_cost=leg.est_cost,
        position_value=leg.position_value,
        is_leveraged_etf=proposal.is_leveraged_etf,
        qty=leg.qty,
        notional=leg.notional,
        ev_pct=proposal.ev_pct,
        probability=proposal.probability,
        is_core=proposal.is_core,
    )
