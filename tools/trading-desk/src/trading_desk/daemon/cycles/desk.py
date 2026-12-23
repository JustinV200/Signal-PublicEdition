"""Desk: what every daemon cycle works with, wired once at start (daemon/run.py).

Threads: desk.db and every broker call (sync, blocking) run on one worker thread through
`offload`, since a sqlite3 connection belongs to the thread that opened it; model calls,
the watcher and the timers run on the event loop. Tests pass an inline offload and fakes
for the model calls.
"""

import asyncio
import logging
import sqlite3
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from trading_desk.agents.context import ResearchBrief
from trading_desk.agents.decider import ResearchAnswer, ResearchRequest
from trading_desk.agents.research import ResearchInputs
from trading_desk.agents.review import ReviewedBatch
from trading_desk.agents.runtime import DecisionLog
from trading_desk.agents.triage import TriageResult
from trading_desk.books import build_ledger
from trading_desk.broker import BookBroker, BookLedger, Watch
from trading_desk.config import Settings, mask_secrets
from trading_desk.daemon.cycles.exits import ExitTracker
from trading_desk.daemon.cycles.state import DaemonState
from trading_desk.daemon.market_calendar import MarketCalendar
from trading_desk.fundamentals import EarningsState
from trading_desk.notify import ActivityFeed, Notifier
from trading_desk.watcher import DayStatsSource, Flag, Watcher

logger = logging.getLogger(__name__)

# Runs a blocking function on the desk.db worker thread and returns its result.
type Offload = Callable[[Callable[[], Any]], Awaitable[Any]]
# decide_and_review with its ReviewSetup bound: (pack, packet_id) -> the reviewed batch.
type DecideFn = Callable[[Any, str], Awaitable[ReviewedBatch]]
# triage with models and log bound: (flags, held symbols) -> the result.
type TriageFn = Callable[[Sequence[Flag], Iterable[str]], Awaitable[TriageResult]]
# run_research with its CallConfig bound: the day's inputs -> the validated brief.
type ResearchFn = Callable[[ResearchInputs], Awaitable[ResearchBrief]]
# ask_research with its CallConfig bound: (question, trading day, packet_id) -> the answer.
type AskFn = Callable[[ResearchRequest, date, str], Awaitable[ResearchAnswer]]


@dataclass
class Desk:
    """The daemon's wiring.

    Attributes:
        settings: The loaded config.
        brokers: Book name -> its broker handle (all share one desk.db connection).
        book_ids: Book name -> books.id.
        watcher: The market watcher.
        prices: Latest price per symbol, as streamed (daemon/prices.py fills it).
        notifier: Texts to the owner.
        log: The decision log.
        state: The status the API reads.
        offload: Runs blocking desk.db/broker work on the worker thread.
        clock: Current time (timezone-aware UTC).
        decide: The reviewed decision call.
        triage: The triage call.
        day_stats: The flagged symbols' day stats (Alpaca snapshots), fetched once per
            escalation for the context pack's price facts.
        exits: Book name -> its code-exit tracker, one per book from the start (only
            touched on the worker thread).
        holdings: Book name -> (held symbols as streamed, code watches), as last read.
        held: Symbols held across books (triage's allowed cadence targets).
        texted: Keys of one-off texts already sent (limit trips, usage-out actions).
        core_days: Book name -> the ET day its core rebalance last ran to the end.
        cycle_lock: One decision cycle at a time, so a triage escalation and a scheduled
            run can't place the same idea twice.
        research: The pre-market research call; None when [research] is off.
        brief: The latest research brief (only its own trading day's goes in packs).
        earnings: Company earnings from Finnhub; None when [fundamentals] is off or has
            no key.
        ask: One on-demand research job (a decider's question); None when [research] is off.
        feed: The news/decision texts' rate cap and digest, built from [notifier].
        calendar: Market holidays and early closes (daemon/market_calendar.py); None until
            fetched or when the fetch failed (weekdays only then).
        calendar_retry_at: After a failed fetch, the time of the next try.
    """

    settings: Settings
    brokers: dict[str, BookBroker]
    book_ids: dict[str, int]
    watcher: Watcher
    prices: Mapping[str, Decimal]
    notifier: Notifier
    log: DecisionLog
    state: DaemonState
    offload: Offload
    clock: Callable[[], datetime]
    decide: DecideFn
    triage: TriageFn
    day_stats: DayStatsSource
    exits: dict[str, ExitTracker] = field(default_factory=dict)
    holdings: dict[str, tuple[tuple[str, ...], tuple[Watch, ...]]] = field(default_factory=dict)
    held: tuple[str, ...] = ()
    texted: set[tuple[Any, ...]] = field(default_factory=set)
    core_days: dict[str, date] = field(default_factory=dict)
    cycle_lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    research: ResearchFn | None = None
    brief: ResearchBrief | None = None
    earnings: EarningsState | None = None
    ask: AskFn | None = None
    feed: ActivityFeed = field(init=False)

    def __post_init__(self) -> None:
        self.feed = ActivityFeed(self.settings.notifier)

    @property
    def db(self) -> sqlite3.Connection:
        """desk.db's connection (every broker holds the same one; worker thread only)."""
        return next(iter(self.brokers.values())).db

    calendar: MarketCalendar | None = None
    calendar_retry_at: datetime | None = None

    def ledger_for(self, book: str) -> Callable[[], BookLedger]:
        """A fresh-ledger builder for the book (worker thread only: it reads desk.db)."""
        broker, book_id = self.brokers[book], self.book_ids[book]
        return lambda: build_ledger(broker.db, book_id, self.clock())

    def record_error(self, book: str, error: str) -> None:
        """Keep error on the book's status for the API, every configured secret masked
        (an exception's text can quote a URL or header with a key in it)."""
        self.state.books[book].last_error = mask_secrets(error, self.settings.secret_values())

    async def text(self, message: str) -> None:
        """Text the owner, every configured secret masked (texts can quote model or error
        text); the notifier never raises and may block, so it runs in a thread."""
        message = mask_secrets(message, self.settings.secret_values())
        logger.info("text: %s", message)
        await asyncio.to_thread(self.notifier.send, message)

    async def text_once(self, key: tuple[Any, ...], message: str) -> None:
        """Text the owner unless a text with this key was already sent since start."""
        if key in self.texted:
            return
        # Recorded before sending: a failed send isn't retried (the notifier logs a warning).
        self.texted.add(key)
        await self.text(message)
