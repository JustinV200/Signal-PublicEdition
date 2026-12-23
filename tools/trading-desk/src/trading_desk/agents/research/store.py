"""desk.db's research tables: the day's brief (research_briefs, 0007/0009) and the
on-demand answers (research_asks, 0009).

One brief row per trading day; a second run the same day replaces it. Stored so a daemon
restarted mid-day still gives the deciders that morning's ideas and held-position reviews.
On-demand answers are only appended, for the EOD and later analysis. Blocking: call on
the desk.db worker thread.
"""

import json
import sqlite3
from collections.abc import Iterable
from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal

from trading_desk.agents.context import HoldingReview, ResearchBrief, ResearchIdea
from trading_desk.agents.decider import ResearchAnswer
from trading_desk.books import trading_day

SAVE_SQL = (
    "INSERT OR REPLACE INTO research_briefs (day, market_note, ideas, holdings, created_at) "
    "VALUES (?, ?, ?, ?, ?)"
)
LOAD_SQL = "SELECT market_note, ideas, holdings FROM research_briefs WHERE day = ?"
SAVE_ASK_SQL = (
    "INSERT INTO research_asks (book_id, day, packet_id, symbol, question, status, findings, "
    "sources, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
)


def save_brief(db: sqlite3.Connection, brief: ResearchBrief) -> None:
    """Store brief as its day's row (prices as exact decimal strings)."""
    ideas = json.dumps([asdict(idea) for idea in brief.ideas], default=str)
    holdings = json.dumps([asdict(review) for review in brief.holdings])
    with db:
        db.execute(
            SAVE_SQL,
            (brief.day.isoformat(), brief.market_note, ideas, holdings, _now()),
        )


def load_brief(db: sqlite3.Connection, day: date) -> ResearchBrief | None:
    """The stored brief for day, or None if research didn't run (or failed) that day."""
    row = db.execute(LOAD_SQL, (day.isoformat(),)).fetchone()
    if row is None:
        return None
    ideas = tuple(_idea(item) for item in json.loads(row[1]))
    holdings = tuple(_review(item) for item in json.loads(row[2]))
    return ResearchBrief(day, row[0], ideas, holdings)


def save_answers(
    db: sqlite3.Connection, book_id: int, packet_id: str, answers: Iterable[ResearchAnswer]
) -> None:
    """Append one research_asks row per answer, dated with today's trading day.

    Args:
        db: desk.db.
        book_id: The asking book's books.id.
        packet_id: The decision packet the questions came from.
        answers: The answers (answered or unavailable).
    """
    now = datetime.now(UTC)
    rows = [
        (book_id, _ny_day(now), packet_id, a.request.symbol, a.request.question, a.status,
         a.findings, json.dumps(list(a.sources)), now.isoformat())
        for a in answers
    ]  # fmt: skip
    with db:
        db.executemany(SAVE_ASK_SQL, rows)


def _ny_day(now: datetime) -> str:
    """now's New York trading day as 'YYYY-MM-DD'."""
    return trading_day(now).isoformat()


def _now() -> str:
    """The current UTC time, ISO."""
    return datetime.now(UTC).isoformat()


def _idea(item: dict) -> ResearchIdea:
    """One stored idea back as a ResearchIdea (it was validated before saving)."""
    prices = {key: None if item[key] is None else Decimal(item[key]) for key in ("stop", "target")}
    return ResearchIdea(**(item | prices | {"sources": tuple(item["sources"])}))


def _review(item: dict) -> HoldingReview:
    """One stored held-position review back (it was validated before saving)."""
    return HoldingReview(**(item | {"sources": tuple(item["sources"])}))
