"""The cost ledger: what the daemon's agents cost per local day, kept in the state file.

The sessions daemon reports each turn's cost (API prices) through `usage
record`. It's the pacing signal when no fresh usage reading exists. Stored as
`state["cost_by_day"] = {"YYYY-MM-DD": usd}`, the newest COST_DAYS_KEPT days.
"""

import math
from datetime import datetime
from typing import Any

COST_DAYS_KEPT = 8
# One record is one turn; anything near this is a bug in the reporter, not spend.
MAX_COST_PER_RECORD_USD = 1000.0


def add_cost(state: dict[str, Any], usd: object, now: datetime) -> dict[str, Any]:
    """The state with `usd` added to today's total (local date of `now`).

    Raises:
        ValueError: `usd` isn't a finite number in 0..MAX_COST_PER_RECORD_USD.
    """
    if isinstance(usd, bool) or not isinstance(usd, int | float) or not math.isfinite(usd):
        raise ValueError("cost_usd isn't a number")
    if not 0 <= usd <= MAX_COST_PER_RECORD_USD:
        raise ValueError(f"cost_usd is outside 0..{MAX_COST_PER_RECORD_USD:g}")
    days = _read_days(state)
    today = now.date().isoformat()
    days[today] = round(days.get(today, 0.0) + usd, 4)
    newest = sorted(days)[-COST_DAYS_KEPT:]
    return {**state, "cost_by_day": {day: days[day] for day in newest}}


def cost_today(state: dict[str, Any], now: datetime) -> float:
    """Today's recorded agent cost in USD (0.0 when nothing is recorded)."""
    return _read_days(state).get(now.date().isoformat(), 0.0)


def _read_days(state: dict[str, Any]) -> dict[str, float]:
    """The stored per-day costs, skipping malformed entries (a hand edit)."""
    stored = state.get("cost_by_day")
    if not isinstance(stored, dict):
        return {}
    return {
        day: float(usd)
        for day, usd in stored.items()
        if isinstance(day, str)
        and isinstance(usd, int | float)
        and not isinstance(usd, bool)
        and math.isfinite(usd)
    }
