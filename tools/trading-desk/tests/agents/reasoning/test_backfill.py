"""The one-time reasoning backfill: only unsummarised theses, never an invented number,
idempotent, and it stops cleanly when usage runs out. The model is a fake."""

import asyncio
import sqlite3
from pathlib import Path

import pytest

from trading_desk.agents.decider import CallConfig
from trading_desk.agents.reasoning import backfill_reasoning, pending_theses
from trading_desk.agents.runtime import (
    AgentRequest,
    AgentResult,
    BadAgentOutput,
    DecisionLog,
    UsageExhausted,
    UsageOut,
)
from trading_desk.store import open_db

GOOD = {
    "catalyst": "earnings beat",
    "why": "momentum",
    "risks": "gap down",
    "exit_plan": "stop at 185",
    "sizing": "small",
}
THESIS_TEXT = ("volume spike, can’t wait", "not priced in")


class FakeRun:
    """A run_agent stand-in: answers (or raises) in turn and records every request."""

    def __init__(self, answers: list) -> None:
        self.answers, self.requests = list(answers), []

    async def __call__(self, request: AgentRequest, log: DecisionLog) -> AgentResult:
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return AgentResult(answer, "c")


def _desk(tmp_path: Path, rows: list[tuple[str, str, str]]) -> sqlite3.Connection:
    """A desk.db with one thesis per (reasoning_by, rationale, priced_in); stop is 185.00."""
    db = open_db(tmp_path / "desk.db")
    with db:
        db.execute(
            "INSERT INTO books (name, mode, pot_cents, preset) VALUES ('a', 'paper', 1, 'x')"
        )
        for n, (by, rationale, priced_in) in enumerate(rows, start=1):
            db.execute(
                "INSERT INTO trades (book_id, symbol, instrument, side, qty, client_order_id) "
                "VALUES (1, 'XYZ', 'equity', 'buy', '1', ?)",
                (f"td-{n}",),
            )
            db.execute(
                "INSERT INTO theses (trade_id, expected_gain_pct, stop, target, probability, "
                "horizon, rationale, usage_out_action, priced_in, reasoning_by, why) "
                "VALUES (?, 5, '185.00', '200', 0.7, '2 days', ?, 'sell', ?, ?, ?)",
                (n, rationale, priced_in, by, "mine" if by else ""),
            )
    return db


def _config(tmp_path: Path, run: FakeRun) -> CallConfig:
    return CallConfig("haiku", 5.0, DecisionLog(tmp_path / "logs", []), run)


def _rows(db: sqlite3.Connection) -> list[tuple]:
    return db.execute("SELECT * FROM theses ORDER BY trade_id").fetchall()


def test_backfill_only_touches_unsummarised_theses_and_is_idempotent(tmp_path):
    rows = [("", *THESIS_TEXT), ("decider", "a", "b"), ("summarised", "a", "b"), ("", " ", "")]
    db = _desk(tmp_path, rows)
    before = _rows(db)
    report = asyncio.run(backfill_reasoning(db, None))
    assert [t.trade_id for t in report.pending] == [1]
    assert _rows(db) == before  # a dry run writes nothing
    run = FakeRun([GOOD])
    report = asyncio.run(backfill_reasoning(db, _config(tmp_path, run)))
    assert (report.summarised, report.failed, report.stopped) == (1, (), False)
    assert len(run.requests) == 1 and run.requests[0].model == "haiku"
    after = _rows(db)
    assert after[1:] == before[1:]
    row = db.execute("SELECT catalyst, reasoning_by FROM theses WHERE trade_id = 1").fetchone()
    assert tuple(row) == ("earnings beat", "summarised")
    assert pending_theses(db) == []
    asyncio.run(backfill_reasoning(db, _config(tmp_path, run)))
    assert len(run.requests) == 1  # a second run makes no call


@pytest.mark.parametrize(
    ("answer", "is_written", "catalyst"),
    [
        ({"catalyst": "Q3 beat on 10-27"}, True, ""),  # numbers the thesis doesn't have
        ({"catalyst": "beat in 2019"}, True, ""),  # ’ must not smuggle in "2019"
        ({"exit_plan": "stop at 185"}, True, "earnings beat"),  # 185 matches "185.00"
        ({"catalyst": "Not stated", "why": ""}, False, ""),  # nothing usable: failed
    ],
)
def test_summary_never_keeps_invented_numbers(tmp_path, answer, is_written, catalyst):
    db = _desk(tmp_path, [("", *THESIS_TEXT)])
    run = FakeRun([GOOD | answer])
    report = asyncio.run(backfill_reasoning(db, _config(tmp_path, run)))
    row = db.execute("SELECT catalyst, exit_plan, reasoning_by FROM theses").fetchone()
    assert (report.summarised, len(report.failed)) == ((1, 0) if is_written else (0, 1))
    assert row[2] == ("summarised" if is_written else "")
    if is_written:
        assert row[0] == catalyst and row[1] == "stop at 185"


def test_usage_out_stops_and_failures_carry_on(tmp_path):
    db = _desk(tmp_path, [("", *THESIS_TEXT)] * 3)
    run = FakeRun([BadAgentOutput("no json", "x"), GOOD, UsageExhausted(UsageOut("rejected"))])
    report = asyncio.run(backfill_reasoning(db, _config(tmp_path, run)))
    assert (len(report.failed), report.summarised, report.stopped) == (1, 1, True)
    by = [r[0] for r in db.execute("SELECT reasoning_by FROM theses ORDER BY trade_id")]
    assert by == ["", "summarised", ""]
