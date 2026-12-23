"""run_daemon / main: start the desk and run every book until stopped (spec 10, 14, 16).

Start: open desk.db (migrated) on the worker thread, sync the books rows, connect each
book to Alpaca, give the watcher the [stream] watchlists, read and reconcile every book
(adopt orphans, re-arm code watches, pin held symbols in the watcher), load today's
research brief if it already ran and the cached earnings, then run the timers (loops.py).
The local HTTP API (trading_desk.api, handlers in views.py) is served on the same loop
from just before the first book read until the desk stops. The CLI's `run` calls main().
"""

import asyncio
import logging
import sqlite3
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime
from functools import partial
from typing import Any

from trading_desk.agents.decider import CallConfig, DeciderConfig
from trading_desk.agents.research import ask_research, run_research
from trading_desk.agents.review import ReviewSetup, decide_and_review
from trading_desk.agents.runtime import DecisionLog
from trading_desk.agents.triage import triage
from trading_desk.api import serve_api
from trading_desk.books import sync_books
from trading_desk.broker import connect_book
from trading_desk.config import (
    DB_PATH,
    LOGS_DIR,
    STATE_DIR,
    ConfigError,
    Settings,
    load_settings,
    mask_secrets,
)
from trading_desk.daemon.cycles import (
    BookStatus,
    DaemonState,
    Desk,
    ExitTracker,
    Offload,
    load_earnings_cache,
    load_research,
    refresh_books,
    research_on_demand,
)
from trading_desk.daemon.lock import DaemonRunningError, hold_daemon_lock, release_daemon_lock
from trading_desk.daemon.logs import setup_logging
from trading_desk.daemon.loops import run_loops
from trading_desk.daemon.prices import PricedWatcher
from trading_desk.daemon.views import api_handlers
from trading_desk.fundamentals import build_earnings
from trading_desk.notify import build_notifier
from trading_desk.store import open_db
from trading_desk.watcher import AlpacaDayStats, MarketFeeds, build_feeds, data_book

logger = logging.getLogger(__name__)

WORKER_THREAD_NAME = "desk-db"


def utc_now() -> datetime:
    """The current UTC time (the daemon's clock)."""
    return datetime.now(UTC)


async def run_daemon(
    settings: Settings, *, stop_event: asyncio.Event, state: DaemonState | None = None
) -> None:
    """Run the desk until stop_event is set.

    Args:
        settings: The loaded config (at least one book).
        stop_event: Set it to stop; open positions are left as they are.
        state: The status object to keep current (the API reads it); a new one if None.

    Raises:
        ValueError: No books are configured.
        sqlite3.Error: desk.db couldn't be opened or migrated.
        OSError: The API couldn't bind its port or write api.json. A book Alpaca can't read
            at start doesn't stop the desk: refresh_books keeps the error on its status
            and the maintenance tick retries it.
    """
    if not settings.books:
        raise ValueError("no [[books]] configured; nothing to trade")
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix=WORKER_THREAD_NAME)
    loop = asyncio.get_running_loop()

    async def offload(work: Callable[[], Any]) -> Any:
        """Run blocking desk.db/broker work on the one worker thread."""
        return await loop.run_in_executor(executor, work)

    db = None
    try:
        db = await offload(lambda: open_db(DB_PATH))
        book_ids = await offload(lambda: sync_books(db, settings))
        desk, feeds = _build_desk(settings, db, offload, state or DaemonState())
        desk.book_ids.update(book_ids)
        async with serve_api(api_handlers(desk), STATE_DIR):
            await refresh_books(desk)
            await load_research(desk)
            await load_earnings_cache(desk)
            logger.info("trading desk running: %s", ", ".join(desk.brokers))
            await run_loops(desk, feeds, stop_event)
    finally:
        if db is not None:
            await offload(db.close)
        executor.shutdown(wait=True)


def _build_desk(
    settings: Settings, db: sqlite3.Connection, offload: Offload, state: DaemonState
) -> tuple[Desk, MarketFeeds]:
    """Wire the Desk and the market feeds (no network yet)."""
    log = DecisionLog(LOGS_DIR, settings.secret_values())
    models = settings.models
    decider = CallConfig(models.decider, models.call_timeout_seconds, log)
    reviewer = CallConfig(models.reviewer, models.call_timeout_seconds, log)
    setup = ReviewSetup(DeciderConfig(decider, settings.leveraged_etfs), reviewer)
    research = settings.research
    researcher = CallConfig(models.research, research.timeout_seconds, log)
    asker = CallConfig(models.research, research.on_demand_timeout_seconds, log)
    watcher = PricedWatcher(settings.stream, settings.signals, utc_now)
    # Set once: refresh_books only replaces held symbols, so the watchlists stay.
    watcher.set_watchlist(settings.stream.watchlist_stocks, settings.stream.watchlist_crypto)
    for book in settings.books:
        state.books.setdefault(book.name, BookStatus())
    desk = Desk(
        settings=settings,
        brokers={b.name: connect_book(b, settings, db) for b in settings.books},
        book_ids={},
        watcher=watcher,
        prices=watcher.last_prices,
        notifier=build_notifier(settings.notifier),
        log=log,
        state=state,
        offload=offload,
        clock=utc_now,
        decide=partial(decide_and_review, setup=setup),
        triage=partial(triage, models=models, log=log),
        day_stats=AlpacaDayStats(data_book(settings), utc_now),
        exits={b.name: ExitTracker(b.name) for b in settings.books},
        research=partial(run_research, config=researcher) if research.enabled else None,
        earnings=build_earnings(settings.fundamentals),
        ask=partial(ask_research, config=asker) if research.enabled else None,
    )
    if desk.ask is not None:
        # The deciders' research lookup needs the desk (its db, clock and ask), so it's
        # bound once the desk exists.
        lookup = partial(research_on_demand, desk)
        desk.decide = partial(decide_and_review, setup=replace(setup, lookup=lookup))
    return desk, build_feeds(settings, watcher, utc_now)


def main() -> int:
    """Run the daemon in the foreground until Ctrl+C or the process is stopped.

    A failure, a bad config included, is logged and also printed as one line on stderr
    (nothing shows under pythonw, where stderr is None and print is a no-op).

    Returns:
        0 after a clean stop, 1 when the config is bad, another daemon is running or the
        desk failed.
    """
    # Opened before the config so a bad one still lands in the log: under pythonw (the
    # at-logon task) stderr is gone and the log is the only trace. No secrets are known
    # yet, so the handler is replaced with a masking one once the config loads.
    setup_logging(LOGS_DIR, ())
    try:
        settings = load_settings()
    except ConfigError as error:
        logger.error("config error: %s", error)
        return _failed(f"config error: {error}")
    log_path = setup_logging(LOGS_DIR, settings.secret_values())
    try:
        lock = hold_daemon_lock(STATE_DIR)
    except DaemonRunningError as error:
        logger.error("%s", error)
        return _failed(str(error))
    try:
        asyncio.run(_run_until_interrupted(settings))
    except KeyboardInterrupt:
        logger.info("trading desk stopped")
    except Exception as error:
        logger.exception("trading desk failed")
        text = mask_secrets(f"{type(error).__name__}: {error}", settings.secret_values())
        return _failed(f"failed: {text} (details in {log_path})")
    finally:
        release_daemon_lock(lock)
    return 0


def _failed(message: str) -> int:
    """Print one stderr line for whoever started the daemon in a terminal; return 1."""
    print(f"trading-desk run: {message}", file=sys.stderr)
    return 1


async def _run_until_interrupted(settings: Settings) -> None:
    """run_daemon with a stop event nothing sets (Ctrl+C cancels the run)."""
    await run_daemon(settings, stop_event=asyncio.Event())
