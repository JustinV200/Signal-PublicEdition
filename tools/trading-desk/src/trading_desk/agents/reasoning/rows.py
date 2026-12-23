"""Theses-table reads and the backfill write for the readable-reasoning columns (D81).

Reads give the console its per-trade reasoning; the backfill reads the old theses that
still have no reasoning and writes the one-time summary. Every write commits before it
returns and re-checks reasoning_by, so a rerun or a race with the daemon is a no-op.
"""

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from trading_desk.agents.decider import REASONING_CAPS

REASONING_BY_DECIDER = "decider"
REASONING_BY_SUMMARY = "summarised"
_FIELDS = tuple(REASONING_CAPS)


@dataclass(frozen=True)
class TradeReasoning:
    """One trade's stored reasoning (old rows: '' fields, reasoning_by '').

    Attributes: trade_id, catalyst, why, risks, exit_plan, sizing, rationale, priced_in,
    review_note, reasoning_by, horizon, expected_gain_pct, probability, source (trades.source).
    """

    trade_id: int
    catalyst: str
    why: str
    risks: str
    exit_plan: str
    sizing: str
    rationale: str
    priced_in: str
    review_note: str
    reasoning_by: str
    horizon: str
    expected_gain_pct: float
    probability: float
    source: str


@dataclass(frozen=True)
class PendingThesis:
    """A thesis the backfill may summarise: trade_id, symbol, side, horizon, stop, target
    (TEXT decimals), expected_gain_pct, probability, rationale, priced_in."""

    trade_id: int
    symbol: str
    side: str
    horizon: str
    stop: str
    target: str
    expected_gain_pct: float
    probability: float
    rationale: str
    priced_in: str


def read_reasoning(db: sqlite3.Connection, trade_ids: Sequence[int]) -> dict[int, TradeReasoning]:
    """trade_id -> its reasoning, for the ids that have a theses row. [] -> {} (no query)."""
    if not trade_ids:
        return {}
    marks = ", ".join("?" for _ in trade_ids)  # placeholders only; the ids are bound
    rows = db.execute(
        "SELECT h.trade_id, h.catalyst, h.why, h.risks, h.exit_plan, h.sizing, h.rationale, "
        "h.priced_in, h.review_note, h.reasoning_by, h.horizon, h.expected_gain_pct, "
        "h.probability, t.source FROM theses h JOIN trades t ON t.id = h.trade_id "
        f"WHERE h.trade_id IN ({marks})",
        tuple(trade_ids),
    ).fetchall()
    return {row[0]: TradeReasoning(*row) for row in rows}


def pending_theses(db: sqlite3.Connection) -> list[PendingThesis]:
    """Theses with reasoning_by = '' and some thesis text (trim(rationale) or trim(priced_in)
    not ''), oldest trade first."""
    rows = db.execute(
        "SELECT h.trade_id, t.symbol, t.side, h.horizon, h.stop, h.target, "
        "h.expected_gain_pct, h.probability, h.rationale, h.priced_in "
        "FROM theses h JOIN trades t ON t.id = h.trade_id "
        "WHERE h.reasoning_by = '' AND (trim(h.rationale) <> '' OR trim(h.priced_in) <> '') "
        "ORDER BY h.trade_id"
    ).fetchall()
    return [PendingThesis(*row) for row in rows]


def save_summary(db: sqlite3.Connection, trade_id: int, fields: Mapping[str, str]) -> bool:
    """Write the five fields and reasoning_by = 'summarised', only while reasoning_by is
    still '' (UPDATE ... WHERE trade_id = ? AND reasoning_by = ''). Commits. True if a row
    changed. The WHERE makes a rerun, or a race with the daemon, a no-op."""
    sets = ", ".join(f"{name} = ?" for name in _FIELDS)
    with db:
        cursor = db.execute(
            f"UPDATE theses SET {sets}, reasoning_by = ? WHERE trade_id = ? AND reasoning_by = ''",
            (*(fields[name] for name in _FIELDS), REASONING_BY_SUMMARY, trade_id),
        )
    return cursor.rowcount > 0
