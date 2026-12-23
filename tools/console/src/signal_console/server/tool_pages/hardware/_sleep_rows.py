"""The activity rows a change between two reads of the Sleep mode page implies (plan 2.5).

Pure: it compares the last served status with the new one and says only what changed.
"""

from datetime import datetime
from typing import Any

MAX_NOTE_CHARS = 120
# The wake's restore line in `lighting` starts like this.
RESTORE_PREFIX = "OpenRGB loaded"


def _clock(iso_text: str | None) -> str | None:
    """`HH:MM` of an ISO time, or None when it is missing or unreadable."""
    try:
        return datetime.fromisoformat(iso_text).strftime("%H:%M") if iso_text else None
    except ValueError:
        return None


def _slept_text(status: dict[str, Any]) -> str:
    until = _clock(status.get("wake_at"))
    count = sum(1 for m in status.get("monitors") or [] if not m.get("is_projector"))
    parts = [f"{count} screen{'' if count == 1 else 's'} dark"]
    if status.get("lighting"):
        parts.append(status["lighting"][0])
    return f"{f'until {until}' if until else 'no wake time'} · {', '.join(parts)}"


def _woke_text(status: dict[str, Any]) -> str:
    restore = next((x for x in status.get("lighting") or [] if x.startswith(RESTORE_PREFIX)), None)
    by = f"by {status['woke_by']} · " if status.get("woke_by") else ""
    return f"{by}screens back{f', {restore}' if restore else ''}"


def sleep_rows(before: dict[str, Any], after: dict[str, Any]) -> list[tuple[str, str]]:
    """`(kind, text)` rows for the change from `before` to `after` (both `status --json`).

    A sleep (asleep now, and wasn't or has a new `since`) is `slept`, a wake `woke`, and each
    note not in `before`'s is a `note`.
    """
    rows: list[tuple[str, str]] = []
    was, is_now = bool(before.get("asleep")), bool(after.get("asleep"))
    if is_now and (not was or before.get("since") != after.get("since")):
        rows.append(("slept", _slept_text(after)))
    elif was and not is_now:
        rows.append(("woke", _woke_text(after)))
    known = set(before.get("notes") or [])
    rows += [("note", n[:MAX_NOTE_CHARS]) for n in after.get("notes") or [] if n not in known]
    return rows
