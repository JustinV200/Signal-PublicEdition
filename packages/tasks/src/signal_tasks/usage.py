"""The usage line shown beside the tasks: 5-hour and weekly windows, running agents, and its age.

Read from tools/usage's usage.json (format in its README). Its reader rules
apply: read the file whole and quickly, and treat a PermissionError (a writer
mid-replace) or bad JSON as "keep your last copy", which is why read_usage
returns None then. The checks the README leaves to the display are done here:
a window whose resets_at has passed is unknown, and an agent not seen for
2 hours is not counted.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

# Matches tools/usage's STALE_AGENT_HOURS.
AGENT_FRESH = timedelta(hours=2)
_OLDEST = datetime.min.replace(tzinfo=UTC)


@dataclass(frozen=True)
class UsageWindow:
    """One rate-limit window: percent used, when it resets and when the reading last changed.

    `changed_at` is None when the file has none (a window stored before the field existed).
    `seen_at` is when a reporter last confirmed it and `source` who that was (the file's
    "status_line", "stream" or "claude /usage"); both None for a window stored before they existed.
    """

    used_pct: float
    resets_at: datetime
    changed_at: datetime | None = None
    seen_at: datetime | None = None
    source: str | None = None


@dataclass(frozen=True)
class LastReading:
    """The newest stored window reading, even one past its reset (it explains "no reading").

    `window` is "five_hour" or "seven_day"; `changed_at` is when it was seen (None if unknown);
    `source` is who wrote it ("status_line" for files from before sources were stored).
    """

    window: str
    used_pct: float
    changed_at: datetime | None
    source: str


@dataclass(frozen=True)
class SessionUsage:
    """One Claude Code session's fresh subagents: how many, and the session's last write."""

    agents: int
    updated_at: datetime | None


@dataclass(frozen=True)
class UsageSummary:
    """What the display needs from usage.json.

    Attributes:
        five_hour: The 5-hour window, or None when unknown or already reset.
        seven_day: The weekly window, the same way.
        fable_week: The Fable week window (reported only), the same way.
        agents: Subagents seen in the last AGENT_FRESH, over every session.
        updated_at: The file's last write, or None if it has none.
        sessions: Fresh subagents per session id; a session with none is left out.
        last_reading: The newest stored window, expired or not; None with no valid window.
    """

    five_hour: UsageWindow | None
    seven_day: UsageWindow | None
    agents: int
    updated_at: datetime | None
    sessions: Mapping[str, SessionUsage] = field(default_factory=dict)
    last_reading: LastReading | None = None
    fable_week: UsageWindow | None = None


NO_USAGE = UsageSummary(None, None, 0, None)


def read_usage(path: Path, now: datetime) -> UsageSummary | None:
    """Summarise usage.json; NO_USAGE if it doesn't exist, None if it can't be read right now.

    Args:
        path: tools/usage/.state/usage.json.
        now: The current time (aware), for the reset and freshness checks.
    """
    try:
        payload = json.loads(path.read_bytes())
    except FileNotFoundError:
        return NO_USAGE
    except (OSError, ValueError):
        return None  # retried on the caller's next tick
    if not isinstance(payload, dict):
        return None
    raw_sessions = payload.get("sessions")
    sessions = _sessions(raw_sessions if isinstance(raw_sessions, dict) else {}, now)
    return UsageSummary(
        _window(payload.get("five_hour"), now),
        _window(payload.get("seven_day"), now),
        sum(session.agents for session in sessions.values()),
        _time(payload.get("updated_at")),
        sessions,
        _last_reading(payload),
        _window(payload.get("fable_week"), now),
    )


def _last_reading(payload: dict[str, Any]) -> LastReading | None:
    """The stored window with the newest seen_at, else changed_at, else the file's updated_at."""
    file_time = _time(payload.get("updated_at"))
    found: list[LastReading] = []
    for name in ("five_hour", "seven_day"):
        raw = payload.get(name)
        used = raw.get("used_pct") if isinstance(raw, dict) else None
        if not isinstance(raw, dict) or isinstance(used, bool) or not isinstance(used, int | float):
            continue
        source = raw.get("source")
        at = _time(raw.get("seen_at")) or _time(raw.get("changed_at")) or file_time
        found.append(
            LastReading(
                name,
                float(used),
                at,
                source if source and isinstance(source, str) else "status_line",
            )
        )
    # A reading with no time at all sorts oldest; max keeps the first (5-hour) on a tie.
    return max(found, key=lambda r: r.changed_at or _OLDEST, default=None)


def _window(raw: Any, now: datetime) -> UsageWindow | None:
    if not isinstance(raw, dict):
        return None
    used, resets_at = raw.get("used_pct"), _time(raw.get("resets_at"))
    if isinstance(used, bool) or not isinstance(used, int | float) or resets_at is None:
        return None
    if resets_at <= now:
        return None
    source = raw.get("source")
    return UsageWindow(
        float(used),
        resets_at,
        _time(raw.get("changed_at")),
        _time(raw.get("seen_at")),
        source if source and isinstance(source, str) else None,
    )


def _sessions(sessions: dict[str, Any], now: datetime) -> dict[str, SessionUsage]:
    """Each session's fresh-agent count; sessions with none are left out."""
    found: dict[str, SessionUsage] = {}
    for session_id, session in sessions.items():
        if not isinstance(session, dict):
            continue
        agents = session.get("agents")
        count = 0
        for agent in agents if isinstance(agents, list) else []:
            seen = _time(agent.get("seen_at")) if isinstance(agent, dict) else None
            count += seen is not None and now - seen < AGENT_FRESH
        if count:
            found[session_id] = SessionUsage(count, _time(session.get("updated_at")))
    return found


def _time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        at = datetime.fromisoformat(value)
    except ValueError:
        return None
    return at if at.tzinfo else at.astimezone()
