"""notify.json's contents and the rate and merge rules applied to them (DESIGN.md 10).

The state is a plain dict, changed only by the Notifier while it holds
.state/rcs.lock, then written back atomically:
- `sent`: per lane (NORMAL_LANE, URGENT_LANE), the times texts went out in the last hour;
- `buffer`: non-urgent notices waiting to merge, and `opened_at`, when the first came;
- `held`: how many texts went to the brief over the cap since the last text out.
These functions only change the dict; they never touch files.
"""

from datetime import datetime, timedelta

from rcs_tool.notify.notice import Notice

NORMAL_LANE, URGENT_LANE = "normal", "urgent"
RATE_WINDOW = timedelta(hours=1)
_SENT, _BUFFER, _OPENED_AT, _HELD = "sent", "buffer", "opened_at", "held"


def take_slot(state: dict, lane: str, cap: int, now: datetime) -> int | None:
    """Claim one send in `lane` under its hourly `cap`.

    Returns:
        The held count to mention in the text (reset to 0; if the send fails the caller
        gives the slot back with release_slot and the count with add_held), or None when
        the cap is used up (the caller then holds the text with add_held).
    """
    sent = state.setdefault(_SENT, {})
    recent = [at for at in _times(sent.get(lane)) if now - at < RATE_WINDOW]
    if len(recent) >= cap:
        sent[lane] = [at.isoformat() for at in recent]
        return None
    sent[lane] = [at.isoformat() for at in [*recent, now]]
    held = state.get(_HELD, 0)
    state[_HELD] = 0
    return held if isinstance(held, int) and held > 0 else 0


def release_slot(state: dict, lane: str, now: datetime) -> None:
    """Give back the send take_slot claimed in `lane` at `now` (its send failed)."""
    sent = state.get(_SENT)
    times = sent.get(lane) if isinstance(sent, dict) else None
    if isinstance(times, list) and now.isoformat() in times:
        times.remove(now.isoformat())


def add_held(state: dict, count: int) -> None:
    """Count `count` more texts that went to the brief over the cap."""
    held = state.get(_HELD, 0)
    state[_HELD] = (held if isinstance(held, int) else 0) + count


def add_to_buffer(state: dict, notice: Notice, now: datetime) -> None:
    """Queue a non-urgent notice to merge; the first one opens the window."""
    buffer = state.get(_BUFFER)
    if not isinstance(buffer, list) or not buffer:
        state[_BUFFER], state[_OPENED_AT] = [], now.isoformat()
    state[_BUFFER].append(
        {"text": notice.text, "priority": notice.priority, "source": notice.source}
    )


def take_due_buffer(state: dict, window_s: float, now: datetime) -> list[Notice]:
    """Empty the buffer once its window has closed, returning what was in it (else [])."""
    buffer = state.get(_BUFFER)
    if not isinstance(buffer, list) or not buffer:
        return []
    opened = _time(state.get(_OPENED_AT))
    # An unreadable or future opening time flushes now, so nothing is stranded.
    if opened is not None and timedelta(0) <= now - opened < timedelta(seconds=window_s):
        return []
    state[_BUFFER], state[_OPENED_AT] = [], None
    return [notice for item in buffer if (notice := _notice(item)) is not None]


def _notice(item: object) -> Notice | None:
    """A buffered item back as a Notice; None for a hand-edited, malformed one."""
    if not isinstance(item, dict):
        return None
    fields = [item.get(name) for name in ("text", "priority", "source")]
    if not all(isinstance(field, str) and field for field in fields):
        return None
    return Notice(*fields)


def _times(values: object) -> list[datetime]:
    """The readable times in a stored list; unreadable ones are dropped."""
    if not isinstance(values, list):
        return []
    return [at for value in values if (at := _time(value)) is not None]


def _time(value: object) -> datetime | None:
    """A stored aware time; None when missing, unreadable or naive (a hand edit)."""
    try:
        moment = datetime.fromisoformat(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return moment if moment.tzinfo is not None else None
