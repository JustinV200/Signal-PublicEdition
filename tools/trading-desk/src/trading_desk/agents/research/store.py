"""save_brief / load_brief: the day's research brief in desk.db (research_briefs, 0007).

One row per trading day; a second run the same day replaces it. Stored so a daemon
restarted mid-day still gives the deciders that morning's ideas. Blocking: call on the
desk.db worker thread.
"""

import json
import sqlite3
from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal

from trading_desk.agents.context import ResearchBrief, ResearchIdea

SAVE_SQL = (
    "INSERT OR REPLACE INTO research_briefs (day, market_note, ideas, created_at) "
    "VALUES (?, ?, ?, ?)"
)
LOAD_SQL = "SELECT market_note, ideas FROM research_briefs WHERE day = ?"


def save_brief(db: sqlite3.Connection, brief: ResearchBrief) -> None:
    """Store brief as its day's row (prices as exact decimal strings)."""
    ideas = json.dumps([asdict(idea) for idea in brief.ideas], default=str)
    with db:
        db.execute(
            SAVE_SQL,
            (brief.day.isoformat(), brief.market_note, ideas, datetime.now(UTC).isoformat()),
        )


def load_brief(db: sqlite3.Connection, day: date) -> ResearchBrief | None:
    """The stored brief for day, or None if research didn't run (or failed) that day."""
    row = db.execute(LOAD_SQL, (day.isoformat(),)).fetchone()
    if row is None:
        return None
    ideas = tuple(_idea(item) for item in json.loads(row[1]))
    return ResearchBrief(day, row[0], ideas)


def _idea(item: dict) -> ResearchIdea:
    """One stored idea back as a ResearchIdea (it was validated before saving)."""
    prices = {key: None if item[key] is None else Decimal(item[key]) for key in ("stop", "target")}
    return ResearchIdea(**(item | prices | {"sources": tuple(item["sources"])}))
