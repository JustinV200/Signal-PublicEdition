"""A Desk on the fake Alpaca from tests/conftest.py, with an inline offload, a recording
notifier and scripted decider/triage calls (no thread, no model, no network)."""

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import pytest

from trading_desk.agents.decider import parse_trades
from trading_desk.agents.review import ReviewedBatch
from trading_desk.agents.runtime import DecisionLog
from trading_desk.agents.triage import TriageResult
from trading_desk.daemon.cycles import BookStatus, DaemonState, Desk, ExitTracker
from trading_desk.notify import Notifier
from trading_desk.watcher import DayStats, Watcher

BOOK = "aggressive"


class RecordingNotifier(Notifier):
    """Keeps every text sent."""

    def __init__(self) -> None:
        self.texts: list[str] = []

    def send(self, text: str) -> bool:
        self.texts.append(text)
        return True


class ScriptedDecider:
    """Stands in for decide_and_review: each call takes the next script entry, an
    exception to raise or a list of symbols to approve (10 shares each, fresh ids)."""

    def __init__(self, script: list[Any]) -> None:
        self.script = list(script)
        self.calls = 0

    async def __call__(self, pack: Any, packet_id: str) -> ReviewedBatch:
        self.calls += 1
        answer = self.script.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        items = [_trade_item(symbol) for symbol in answer]
        trades, _ = parse_trades(items, f"call{self.calls}")
        return ReviewedBatch(tuple(trades), (), "")


def _trade_item(symbol: str) -> dict[str, Any]:
    """A decider trade as the model writes it: buy 10 at market, sell on usage-out."""
    thesis = {
        "expected_gain_pct": 5, "stop": "9", "target": 12, "probability": 0.7,
        "horizon": "2 days", "rationale": "test", "usage_out": "sell", "priced_in": "test",
    }  # fmt: skip
    return {"symbol": symbol, "asset_class": "equity", "side": "buy", "qty": 10, "thesis": thesis}


async def _inline(work: Callable[[], Any]) -> Any:
    """Offload without a thread: tests share the in-memory desk.db's thread."""
    return work()


async def _no_triage(flags: Any, held: Any) -> TriageResult:
    return TriageResult()


class NoDayStats:
    """A DayStatsSource with nothing to say (every price fact unknown)."""

    def fetch(self, symbols: Any) -> dict[str, DayStats]:
        return {}


@pytest.fixture
def make_desk(make_broker, settings, tmp_path) -> Callable[..., Desk]:
    """make_desk(decider script) -> a Desk on the aggressive book only."""

    def make(script: list[Any] | None = None) -> Desk:
        broker = make_broker(BOOK)
        clock = lambda: datetime.now(UTC)  # noqa: E731 - matches place()'s own timestamps
        return Desk(
            settings=settings,
            brokers={BOOK: broker},
            book_ids={BOOK: broker.book_id()},
            watcher=Watcher(settings.stream, settings.signals, clock),
            prices={},
            notifier=RecordingNotifier(),
            log=DecisionLog(tmp_path, []),
            state=DaemonState({BOOK: BookStatus()}),
            offload=_inline,
            clock=clock,
            decide=ScriptedDecider(script or []),
            triage=_no_triage,
            day_stats=NoDayStats(),
            exits={BOOK: ExitTracker(BOOK)},
        )

    return make
