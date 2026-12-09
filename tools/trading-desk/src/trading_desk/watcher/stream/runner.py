"""StreamRunner: one shared Alpaca market-data stream, kept alive as an asyncio task (spec 7.4).

Connects, authenticates, subscribes to trades and minute bars for symbols(), and hands each
event to the watcher. The symbol set is re-read every few seconds and on every frame, so
agent adds and expiries resubscribe without a reconnect (unsubscribes go first, to stay
under the cap). A dropped connection reconnects with exponential backoff and then fills
the missed minute bars over REST. A 406 (another process holds Alpaca's one connection per
login), 401/402 (bad keys) or 409 (not in the plan) won't fix themselves, so they back off on
a longer schedule and say so in the log. The wait only starts over after a session that
delivered data or stayed up a full max backoff, so a post-auth error can't loop at 1 s.

alpaca-py's own stream clients aren't used: run() owns the event loop (asyncio.run),
subscribing from inside the loop blocks on run_coroutine_threadsafe(...).result(), and
their silent internal reconnect leaves no hook for the gap-fill.
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from websockets.exceptions import WebSocketException

from trading_desk.config import Secret
from trading_desk.watcher.market import Bar, Trade
from trading_desk.watcher.stream.history import BarHistory
from trading_desk.watcher.stream.protocol import (
    AUTHENTICATED,
    CONNECTED,
    SLOW_RETRY_CODES,
    StreamError,
    auth_message,
    expect_status,
    read_events,
    subscription_message,
)
from trading_desk.watcher.stream.socket import OPEN_TIMEOUT_S, Connect, Socket

log = logging.getLogger(__name__)

# How often the symbol set is re-checked when no frames arrive.
SYMBOL_CHECK_S = 5.0
# Network-level failures that mean "reconnect", as opposed to a bug.
RECONNECT_ERRORS = (StreamError, OSError, TimeoutError, WebSocketException)


@dataclass(frozen=True)
class Backoff:
    """Reconnect waits: first_s, doubling per failure, capped at max_s. Errors that won't
    fix themselves (406, 401/402, 409) use the longer limit_* pair."""

    first_s: float = 1.0
    max_s: float = 60.0
    limit_first_s: float = 60.0
    limit_max_s: float = 600.0

    def delay(self, failures: int, is_slow: bool) -> float:
        """Seconds to wait after the given number of failures in a row (>= 1)."""
        first, ceiling = (
            (self.limit_first_s, self.limit_max_s) if is_slow else (self.first_s, self.max_s)
        )
        return min(first * 2 ** (failures - 1), ceiling)


@dataclass(frozen=True)
class StreamTarget:
    """Which stream and how to log in. The keys are revealed only in the auth frame.

    Attributes:
        name: For logs ("stocks", "crypto").
        url: The websocket endpoint.
        key_id, secret_key: Market-data keys (a book's).
    """

    name: str
    url: str
    key_id: Secret
    secret_key: Secret


@dataclass(frozen=True)
class StreamHooks:
    """Where the runner's inputs and outputs go.

    Attributes:
        symbols: The symbols to stream now.
        on_bar, on_trade: Event handlers (the watcher's).
        history: REST bars for the reconnect gap-fill; None skips it.
        sleep: Awaitable wait (asyncio.sleep; a recorder in tests).
        clock: The current time (UTC); bounds the gap-fill.
        max_gap: Longest stretch the gap-fill replays (the signal window), so a long outage
            doesn't flood the signals with old bars.
    """

    symbols: Callable[[], Sequence[str]]
    on_bar: Callable[[Bar], None]
    on_trade: Callable[[Trade], None]
    history: BarHistory | None = None
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep
    clock: Callable[[], datetime] = lambda: datetime.now(UTC)
    max_gap: timedelta = timedelta(minutes=30)


DEFAULT_BACKOFF = Backoff()


class StreamRunner:
    """Keeps one stream connected forever (run()). is_connected is False while it's down,
    which the context pack reports as a stale source."""

    def __init__(
        self,
        target: StreamTarget,
        connect: Connect,
        hooks: StreamHooks,
        backoff: Backoff = DEFAULT_BACKOFF,
    ) -> None:
        self._target = target
        self._connect = connect
        self._hooks = hooks
        self._backoff = backoff
        self._subscribed: set[str] = set()
        self._last_bar_at: datetime | None = None
        self._got_data = False
        self.is_connected = False

    async def run(self) -> None:
        """Connect, stream, and reconnect with backoff, forever. Only a bug escapes."""
        failures = 0
        while True:
            started = time.monotonic()
            self._got_data = False
            # _session only ends by raising: a connection is read until it fails.
            try:
                await self._session(is_reconnect=self._last_bar_at is not None)
            except RECONNECT_ERRORS as error:
                # Only a session that delivered data (or lasted a full max backoff) was
                # healthy; one that died right after auth/subscribe keeps backing off.
                lasted = time.monotonic() - started >= self._backoff.max_s
                failures = 1 if self._got_data or lasted else failures + 1
                self.is_connected = False
                is_slow = isinstance(error, StreamError) and error.code in SLOW_RETRY_CODES
                delay = self._backoff.delay(failures, is_slow)
                self._log_drop(error, is_slow, delay)
                await self._hooks.sleep(delay)

    async def _session(self, is_reconnect: bool) -> None:
        """One connection: handshake, subscribe, gap-fill, then read frames until it drops."""
        socket = await self._connect(self._target.url)
        try:
            expect_status(await _recv(socket), CONNECTED)
            await socket.send(auth_message(self._target.key_id, self._target.secret_key))
            expect_status(await _recv(socket), AUTHENTICATED)
            self.is_connected = True
            self._subscribed = set()
            await self._sync_symbols(socket)
            if is_reconnect:
                await self._fill_gap()
            await self._read_frames(socket)
        finally:
            await socket.close()

    async def _read_frames(self, socket: Socket) -> None:
        """Dispatch frames until the connection fails; resync symbols as it goes."""
        while True:
            try:
                frame = await asyncio.wait_for(socket.recv(), SYMBOL_CHECK_S)
            except TimeoutError:
                frame = None
            if frame is not None:
                events = read_events(frame)
                self._got_data = self._got_data or bool(events)
                for event in events:
                    self._dispatch(event)
            await self._sync_symbols(socket)

    def _dispatch(self, event: Bar | Trade) -> None:
        """Hand one event to the watcher, tracking the newest bar for the gap-fill."""
        if isinstance(event, Trade):
            self._hooks.on_trade(event)
            return
        if self._last_bar_at is None or event.at > self._last_bar_at:
            self._last_bar_at = event.at
        self._hooks.on_bar(event)

    async def _sync_symbols(self, socket: Socket) -> None:
        """Subscribe/unsubscribe so the stream carries exactly symbols()."""
        wanted = list(dict.fromkeys(self._hooks.symbols()))
        dropped = [symbol for symbol in self._subscribed if symbol not in wanted]
        added = [symbol for symbol in wanted if symbol not in self._subscribed]
        if dropped:
            await socket.send(subscription_message("unsubscribe", dropped))
        if added:
            await socket.send(subscription_message("subscribe", added))
        self._subscribed = set(wanted)

    async def _fill_gap(self) -> None:
        """Feed the minute bars missed while down (REST). A failure only logs: the live
        stream matters more than the gap."""
        if self._hooks.history is None or self._last_bar_at is None or not self._subscribed:
            return
        since = max(self._last_bar_at, self._hooks.clock() - self._hooks.max_gap)
        try:
            bars = await asyncio.to_thread(
                self._hooks.history.fetch_bars, sorted(self._subscribed), since
            )
        except Exception as error:  # any REST failure; logged, the stream goes on
            log.warning("%s gap-fill failed: %s", self._target.name, type(error).__name__)
            return
        for bar in bars:
            self._dispatch(bar)

    def _log_drop(self, error: Exception, is_slow: bool, delay: float) -> None:
        """Log why the stream dropped and how long until the next try (never a key)."""
        if is_slow:
            log.error(
                "%s stream: %s; this won't fix itself (406 = another process holds Alpaca's "
                "one connection, 401/402 = bad keys, 409 = not in the plan); retrying in %.0fs",
                self._target.name,
                error,
                delay,
            )
            return
        log.warning("%s stream dropped (%s); retrying in %.0fs", self._target.name, error, delay)


async def _recv(socket: Socket) -> str | bytes:
    """One handshake frame, or TimeoutError if the server stays silent."""
    return await asyncio.wait_for(socket.recv(), OPEN_TIMEOUT_S)
