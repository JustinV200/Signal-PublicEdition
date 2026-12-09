"""run_decision: one decision cycle for one book (spec 7.6, 7.16, 7.17).

Fresh read of the book (order statuses, ledger, snapshot, marks) -> context pack ->
decider and day reviewer (decide_and_review) -> execution.place_approved -> texts: every
order sent, each limit trip once, and the drawdown halt stored with books.set_halted.
A paused or halted book is skipped; a pause that lands while the decider runs drops
that cycle's approved trades. Usage running out places nothing (usage_out.py). The
EOD daily summary text is daemon/summary.py, sent even when this cycle is skipped or fails.
"""

import logging
from datetime import datetime
from decimal import Decimal
from typing import Any

from trading_desk.agents.execution import PlacementReport, place_approved
from trading_desk.books import set_halted, trading_day
from trading_desk.broker import Proposal
from trading_desk.daemon.cycles.book_view import read_book
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.pack import CycleRequest, build_pack
from trading_desk.daemon.cycles.usage_out import agent_call
from trading_desk.notify import Trade, limit_trip_text, trade_text

logger = logging.getLogger(__name__)


async def run_decision(desk: Desk, book: str, request: CycleRequest) -> None:
    """Run one decision cycle for book. Cycles run one at a time (desk.cycle_lock).

    Raises:
        BrokerError: The book couldn't be read (nothing was decided or sent).
        AgentError: The decider or first review failed (not usage-out); nothing placed.
    """
    async with desk.cycle_lock:
        status = desk.state.books[book]
        if not desk.state.can_trade(book):
            logger.info("skipping %s cycle for %s: paused or halted", request.trigger, book)
            return
        broker, book_id, now = desk.brokers[book], desk.book_ids[book], desk.clock()
        view = await desk.offload(lambda: read_book(broker, book_id, now))
        status.is_halted = view.account.state.halted
        if status.is_halted:
            return
        status.last_error = None
        packet_id = f"{book}-{request.trigger}-{now:%Y%m%dT%H%M%S}"
        pack = build_pack(desk, book, view, request)
        batch = await agent_call(desk, desk.decide(pack, packet_id))
        if batch is not None and batch.approved and not desk.state.can_trade(book):
            # Paused (or halted) while the decider ran: nothing from this cycle may go out.
            dropped = len(batch.approved)
            logger.info("%s paused mid-cycle; dropped %d approved trades", book, dropped)
        elif batch is not None and batch.approved:
            ledger_for = desk.ledger_for(book)
            report = await desk.offload(
                lambda: place_approved(broker, batch.approved, ledger_for, desk.log, packet_id)
            )
            await _after_placement(desk, book, report, now)
        if batch is not None and batch.daily_summary:
            logger.info("%s daily summary: %s", book, batch.daily_summary)
        status.last_cycle, status.last_trigger = now, request.trigger


async def _after_placement(desk: Desk, book: str, report: PlacementReport, now: datetime) -> None:
    """Text each order sent and each limit trip (once per limit, book and ET day); store a
    drawdown halt."""
    for trade, outcomes in report.results:
        for outcome in outcomes:
            if outcome.order is not None:
                await desk.text(trade_text(_trade(book, trade.proposal, outcome.order)))
    day = trading_day(now)
    for trip in report.trips:
        await desk.text_once(("trip", book, trip.limit, day), limit_trip_text(trip))
    if report.halt_book:
        book_id = desk.book_ids[book]
        await desk.offload(lambda: set_halted(desk.brokers[book].db, book_id, True))
        desk.state.books[book].is_halted = True
    if report.errors:
        logger.error("%s placement errors: %s", book, "; ".join(report.errors))
        desk.record_error(book, "; ".join(report.errors))


def _trade(book: str, proposal: Proposal, order: dict[str, Any]) -> Trade:
    """The text's view of a sent order: Alpaca's side and size, the limit price if any."""
    size = f"${order['notional']}" if order.get("notional") else str(order.get("qty", ""))
    price = order.get("filled_avg_price") or order.get("limit_price")
    return Trade(
        book=book,
        status="placed",
        side=str(order.get("side", proposal.side)),
        symbol=proposal.symbol,
        size=size,
        price=None if price is None else Decimal(str(price)),
    )
