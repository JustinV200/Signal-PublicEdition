"""triage_batch: one drained flag batch through Haiku triage, then an escalation if asked.

Cadence requests go to the watcher (refusals logged). KG takeaways are only logged until
the knowledge graph lands (M2). An escalation texts each news story behind it once
(activity.text_news), then runs a decision cycle for every book that can trade: flags
are about symbols, not books, and any book may act on them. The flagged symbols' day
stats are fetched once for all those cycles (one snapshot call per asset class); if the
fetch fails the cycles still run, with those numbers unknown.

check_day_moves runs before each batch is drained: one snapshot call per asset class for
every streamed symbol, handed to the watcher for its day-move flags (riding the triage
timer keeps it to one fetch per batch, not one per minute).
"""

import asyncio
import logging
from collections.abc import Mapping, Sequence

from trading_desk.agents.context import TRIGGER_ESCALATION
from trading_desk.agents.triage import apply_cadence
from trading_desk.daemon.cycles.activity import text_news
from trading_desk.daemon.cycles.decision import run_decision
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.pack import CycleRequest
from trading_desk.daemon.cycles.usage_out import agent_call
from trading_desk.watcher import DayStats, Flag

logger = logging.getLogger(__name__)


async def triage_batch(desk: Desk, flags: tuple[Flag, ...]) -> None:
    """Triage flags; on escalation run each book's decision cycle.

    A book whose cycle fails is logged with its error on the book's status; the other
    books still run.
    """
    call = desk.triage(flags, desk.held)
    result = await agent_call(desk, call, is_answer=lambda r: not r.is_fallback)
    if result is None:
        return
    for refusal in apply_cadence(result, desk.watcher):
        logger.info("cadence request refused: %s", refusal)
    for takeaway in result.kg_writes:
        # TODO: write to the knowledge graph (M2, spec 7.8); framed untrusted there too.
        logger.info("triage KG takeaway (not stored yet): %s", takeaway)
    if not result.escalate:
        return
    await text_news(desk, flags, result.reasons)
    day_stats = await _day_stats(desk, sorted({flag.symbol for flag in flags}))
    request = CycleRequest(TRIGGER_ESCALATION, flags, result.reasons, day_stats)
    for book in desk.brokers:
        await run_cycle_safely(desk, book, request)


async def run_cycle_safely(desk: Desk, book: str, request: CycleRequest) -> None:
    """run_decision, with any error logged and kept on the book's status (the timers go on)."""
    try:
        await run_decision(desk, book, request)
    except Exception as error:  # noqa: BLE001 - one book's failure must not stop the desk
        logger.exception("%s cycle for %s failed", request.trigger, book)
        desk.record_error(book, f"{type(error).__name__}: {error}")


async def check_day_moves(desk: Desk) -> None:
    """Fetch every streamed symbol's day stats and let the watcher raise day-move flags.
    A failed fetch is logged and skipped (the next batch tries again)."""
    symbols = desk.watcher.news_symbols()
    if symbols:
        desk.watcher.on_day_stats(await _day_stats(desk, symbols))


async def _day_stats(desk: Desk, symbols: Sequence[str]) -> Mapping[str, DayStats]:
    """symbols' day stats, or none when they can't be read (logged)."""
    try:
        return await asyncio.to_thread(desk.day_stats.fetch, list(symbols))
    except Exception:  # noqa: BLE001 - price facts are optional; the cycles run without them
        logger.exception("day stats for %s unavailable", ", ".join(symbols))
        return {}
