"""The daemon's side of research: the pre-market run, and the decider's on-demand jobs.

`research_day` runs once per trading day before the pre-market decisions
(daemon/scheduled/timers.py). It never blocks or fails a decision cycle: any error is
logged and the desk decides without ideas, and a call still running at premarket_time
just misses that run's packs. Usage running out goes through agent_call like every model
call. The brief is stored in desk.db and reloaded at start (`load_research`), so a restart
keeps the day's ideas. The researcher is told which held symbols are agent trades (to
review) and which are only code-managed core (broker.agent_trade_symbols).

`research_on_demand` is the decider's research lookup (agents.review.ResearchLookup):
one web job per question, run concurrently, each under [research]
on_demand_timeout_seconds. A failed or timed-out job comes back "unavailable"; only usage
running out propagates (so the decision places nothing). It runs inside the decision
cycle (under desk.cycle_lock), so other books' decisions wait for it, but code exits,
usage-out actions and upkeep run on their own timers and are never held up.
"""

import asyncio
import logging
import sqlite3
from datetime import date

from trading_desk.agents.context import ResearchBrief
from trading_desk.agents.decider import STATUS_UNAVAILABLE, ResearchAnswer, ResearchRequest
from trading_desk.agents.research import ResearchInputs, load_brief, save_answers, save_brief
from trading_desk.agents.runtime import UsageExhausted
from trading_desk.books import trading_day
from trading_desk.broker import agent_trade_symbols, symbol_key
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
    db = desk.db
    agent_keys = await desk.offload(lambda: _agent_symbols(desk, db))
    sleeve = tuple(s for s in desk.held if symbol_key(s) in agent_keys)
    core = tuple(s for s in desk.held if symbol_key(s) not in agent_keys)
    inputs = ResearchInputs(
        day, stream.watchlist_stocks, stream.watchlist_crypto, sleeve, core, rankings
    )
    brief = await agent_call(desk, desk.research(inputs))
    if brief is None:
        return  # usage ran out; agent_call has handled it
    desk.brief = brief
    logger.info("research for %s: %d ideas, %d held reviews", day, len(brief.ideas),
                len(brief.holdings))  # fmt: skip
    try:
        await desk.offload(lambda: save_brief(db, brief))
    except Exception:  # noqa: BLE001 - the ideas still serve today; only a restart loses them
        logger.exception("couldn't store the research brief for %s", day)


def _agent_symbols(desk: Desk, db: sqlite3.Connection) -> frozenset[str]:
    """Worker thread: symbol_keys with an open agent (non-core) trade in any book."""
    keys = [agent_trade_symbols(db, book_id) for book_id in desk.book_ids.values()]
    return frozenset().union(*keys)


async def research_on_demand(
    desk: Desk, book: str, requests: tuple[ResearchRequest, ...], packet_id: str
) -> tuple[ResearchAnswer, ...]:
    """Run each question as its own web job, concurrently, and store the answers.

    Args:
        desk: The desk (desk.ask must be set).
        book: The asking book.
        requests: The decider's new questions.
        packet_id: The decision packet's id.

    Returns:
        One answer per request, in order (unavailable when its job failed or timed out).

    Raises:
        UsageExhausted: A job hit the usage limit (the decision places nothing).
    """
    day = trading_day(desk.clock())
    tasks = [asyncio.create_task(_job(desk, r, day, packet_id)) for r in requests]
    try:
        answers = tuple(await asyncio.gather(*tasks))
    except BaseException:
        # Usage-out (or our own cancellation): stop the other jobs too, so none keeps
        # searching or logging after the decision is over.
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        raise
    db, book_id = desk.db, desk.book_ids[book]
    try:
        await desk.offload(lambda: save_answers(db, book_id, packet_id, answers))
    except Exception:  # noqa: BLE001 - the decision log still has them; the decider goes on
        logger.exception("couldn't store %s's research answers", book)
    return answers


async def _job(desk: Desk, request: ResearchRequest, day: date, packet_id: str) -> ResearchAnswer:
    """One question under the on-demand timeout; any failure but usage-out is unavailable."""
    timeout = desk.settings.research.on_demand_timeout_seconds
    try:
        return await asyncio.wait_for(desk.ask(request, day, packet_id), timeout)
    except UsageExhausted:
        raise
    except Exception:  # noqa: BLE001 - a lost question must not cost the decision
        # Model-written text: on one line, so it can't fake extra log lines.
        logger.exception("research job failed: %s", " ".join(request.question.split()))
        return ResearchAnswer(request, STATUS_UNAVAILABLE)


async def load_research(desk: Desk) -> None:
    """Load today's stored brief at start, if research already ran (errors logged)."""
    day = trading_day(desk.clock())
    try:
        db = desk.db
        desk.brief = await desk.offload(lambda: load_brief(db, day))
    except Exception:  # noqa: BLE001 - a missing brief only means no ideas today
        logger.exception("couldn't load today's research brief")


def todays_brief(desk: Desk) -> ResearchBrief | None:
    """The desk's brief if it is for the current trading day, else None (it expires)."""
    brief = desk.brief
    return brief if brief is not None and brief.day == trading_day(desk.clock()) else None
