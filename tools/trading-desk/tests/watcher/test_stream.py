"""StreamRunner against a scripted fake socket: reconnect backoff, 406, resubscribe, gap-fill.

No network and no real sleeps: the fake sleep records each wait and ends the run after a few.
"""

import asyncio
import json
import logging
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from trading_desk.config import Secret
from trading_desk.watcher import Bar, StreamHooks, StreamRunner, StreamTarget, Trade

T0 = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
CONNECTED = '[{"T":"success","msg":"connected"}]'
AUTHENTICATED = '[{"T":"success","msg":"authenticated"}]'


def _error(code: int) -> str:
    return json.dumps([{"T": "error", "code": code, "msg": "x"}])


LIMIT = '[{"T":"error","code":406,"msg":"connection limit exceeded"}]'
TARGET = StreamTarget("stocks", "wss://fake", Secret("KEYID123"), Secret("SECRET456"))


class StopRun(Exception):
    """Ends the runner's forever loop from the fake sleep."""


class FakeSocket:
    """Replays frames, then drops the connection (OSError), recording what was sent."""

    def __init__(self, *frames: str) -> None:
        self._frames = list(frames)
        self.sent: list[dict] = []

    async def send(self, message: str) -> None:
        self.sent.append(json.loads(message))

    async def recv(self) -> str:
        if not self._frames:
            raise ConnectionResetError("dropped")
        return self._frames.pop(0)

    async def close(self) -> None:
        pass


class FakeHistory:
    def __init__(self, bars: list[Bar]) -> None:
        self.bars = bars
        self.calls: list[tuple[list[str], datetime]] = []

    def fetch_bars(self, symbols: Sequence[str], since: datetime) -> list[Bar]:
        self.calls.append((list(symbols), since))
        return self.bars


def _bar_frame(symbol: str, minute: int) -> str:
    at = (T0 + timedelta(minutes=minute)).isoformat()
    return json.dumps(
        [{"T": "b", "S": symbol, "o": 1.5, "h": 2, "l": 1, "c": 1.25, "v": 9, "t": at}]
    )


def _runner(connections: list, hooks: StreamHooks) -> StreamRunner:
    async def connect(_url: str) -> FakeSocket:
        result = connections.pop(0)
        if isinstance(result, Exception):
            raise result
        return result

    return StreamRunner(TARGET, connect, hooks)


def _sleeper(waits: list[float], stop_after: int):
    async def sleep(seconds: float) -> None:
        waits.append(seconds)
        if len(waits) >= stop_after:
            raise StopRun

    return sleep


def test_reconnect_resubscribes_and_fills_the_gap() -> None:
    wanted = ["AAPL"]
    bars: list[Bar] = []
    trades: list[Trade] = []

    def on_bar(bar: Bar) -> None:
        bars.append(bar)
        wanted[:] = ["MSFT"]  # an agent add / expiry mid-session

    trade = json.dumps([{"T": "t", "S": "AAPL", "p": 101.37, "s": 5, "t": T0.isoformat()}])
    first = FakeSocket(CONNECTED, AUTHENTICATED, trade, _bar_frame("AAPL", 0))
    second = FakeSocket(CONNECTED, AUTHENTICATED)
    one = Decimal(1)
    missed = Bar("MSFT", T0 + timedelta(minutes=1), one, one, one, one, one)
    history = FakeHistory([missed])
    waits: list[float] = []
    hooks = StreamHooks(
        lambda: wanted,
        on_bar,
        trades.append,
        history,
        _sleeper(waits, 2),
        clock=lambda: T0 + timedelta(hours=1),
        max_gap=timedelta(minutes=10),
    )
    with pytest.raises(StopRun):
        asyncio.run(_runner([first, second], hooks).run())

    assert first.sent[0] == {"action": "auth", "key": "KEYID123", "secret": "SECRET456"}
    assert first.sent[1:] == [
        {"action": "subscribe", "trades": ["AAPL"], "bars": ["AAPL"]},
        {"action": "unsubscribe", "trades": ["AAPL"], "bars": ["AAPL"]},
        {"action": "subscribe", "trades": ["MSFT"], "bars": ["MSFT"]},
    ]
    assert second.sent[1:] == [{"action": "subscribe", "trades": ["MSFT"], "bars": ["MSFT"]}]
    # Gap-fill for what is subscribed now, from the last bar seen unless that's too old.
    assert history.calls == [(["MSFT"], T0 + timedelta(minutes=50))]
    assert [bar.symbol for bar in bars] == ["AAPL", "MSFT"]
    # Exact Decimal prices, not floats.
    assert (str(bars[0].close), str(trades[0].price)) == ("1.25", "101.37")
    # The first session delivered data, so the wait starts over; the second (only the
    # gap-fill, no live data) counts as a failure.
    assert waits == [1.0, 2.0]
    # Gap-fill start is bounded: now (T0 + 1 h) minus max_gap (10 min), not the old last bar.


@pytest.mark.parametrize(
    ("make_connection", "expected_waits"),
    [
        # Network failures before auth: 1 s, doubling.
        (lambda: OSError("unreachable"), [1.0, 2.0, 4.0]),
        # 406: another process holds the one connection, so the long schedule.
        (lambda: FakeSocket(CONNECTED, LIMIT), [60.0, 120.0, 240.0]),
        # Bad keys (401) and not-in-plan (409) won't fix themselves either.
        (lambda: FakeSocket(CONNECTED, _error(401)), [60.0, 120.0, 240.0]),
        (lambda: FakeSocket(CONNECTED, AUTHENTICATED, _error(409)), [60.0, 120.0, 240.0]),
        # Any other error right after auth must not reset the backoff (was a 1 s loop).
        (lambda: FakeSocket(CONNECTED, AUTHENTICATED, _error(410)), [1.0, 2.0, 4.0]),
    ],
)
def test_failed_connects_back_off_and_never_log_keys(
    make_connection, expected_waits: list[float], caplog: pytest.LogCaptureFixture
) -> None:
    waits: list[float] = []
    hooks = StreamHooks(
        lambda: ["AAPL"], lambda _b: None, lambda _t: None, None, _sleeper(waits, 3)
    )
    runner = _runner([make_connection() for _ in range(3)], hooks)
    with caplog.at_level(logging.DEBUG), pytest.raises(StopRun):
        asyncio.run(runner.run())
    assert waits == expected_waits
    assert not runner.is_connected
    assert "KEYID123" not in caplog.text and "SECRET456" not in caplog.text
