"""The daemon's side of pre-market research: run it, keep the brief, hand it to the packs.

`research_day` runs once per trading day before the pre-market decisions (loops.py). It
never blocks or fails a decision cycle: any error is logged and the desk decides without
ideas, and a call still running at premarket_time just misses that run's packs. Usage
running out goes through agent_call like every model call. The brief is stored in
desk.db and reloaded at start (`load_research`), so a restart keeps the day's ideas.
"""

import logging
import sqlite3

from trading_desk.agents.context import ResearchBrief
from trading_desk.agents.research import ResearchInputs, load_brief, save_brief
from trading_desk.books import trading_day
from trading_desk.daemon.cycles.desk import Desk
from trading_desk.daemon.cycles.usage_out import agent_call

logger = logging.getLogger(__name__)


async def research_day(desk: Desk) -> None:
    """Run the research call for today and keep its brief (stored and on the desk).

    Errors are logged, never raised (the research timer must outlive a bad day): the
    pre-market run goes on without ideas.
    """
    if desk.research is None:
        return
    try:
        await _research(desk)
    except Exception:  # noqa: BLE001 - research is optional; the desk decides without it
        logger.exception("pre-market research failed; deciding without ideas")


async def _research(desk: Desk) -> None:
    """research_day's body: build the inputs, call, keep the brief (may raise)."""
    day = trading_day(desk.clock())
    stream = desk.settings.stream
    rankings = tuple((symbol, signals.score) for symbol, signals in desk.watcher.ranked())
    inputs = ResearchInputs(
        day, stream.watchlist_stocks, stream.watchlist_crypto, desk.held, rankings
    )
    brief = await agent_call(desk, desk.research(inputs))
    if brief is None:
        return  # usage ran out; agent_call has handled it
    desk.brief = brief
    logger.info("research for %s: %d ideas", day, len(brief.ideas))
    db = _db(desk)
    try:
        await desk.offload(lambda: save_brief(db, brief))
    except Exception:  # noqa: BLE001 - the ideas still serve today; only a restart loses them
        logger.exception("couldn't store the research brief for %s", day)


async def load_research(desk: Desk) -> None:
    """Load today's stored brief at start, if research already ran (errors logged)."""
    day = trading_day(desk.clock())
    try:
        db = _db(desk)
        desk.brief = await desk.offload(lambda: load_brief(db, day))
    except Exception:  # noqa: BLE001 - a missing brief only means no ideas today
        logger.exception("couldn't load today's research brief")


def todays_brief(desk: Desk) -> ResearchBrief | None:
    """The desk's brief if it is for the current trading day, else None (it expires)."""
    brief = desk.brief
    return brief if brief is not None and brief.day == trading_day(desk.clock()) else None


def _db(desk: Desk) -> sqlite3.Connection:
    """desk.db's connection (all brokers hold the same one)."""
    return next(iter(desk.brokers.values())).db
