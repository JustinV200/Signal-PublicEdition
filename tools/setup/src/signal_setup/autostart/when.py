"""When a task runs: read it from a backend's raw triggers, and check a `--when` edit.

Pure functions, no I/O. A `when` is JSON-ready: {"kind": "logon"}, {"kind": "daily",
"times": ["07:00"]}, {"kind": "interval", "minutes": 10} or {"kind": "other"} (anything
setup can't change: weekly, a calendar expression it doesn't parse, mixed triggers).
backends/windows_tasks.py feeds when_from_windows, backends/systemd_units.py feeds
when_from_timer_file, and edit.py checks `setup autostart <tool> set --when ...` with parse_when.
"""

import re
from datetime import datetime

from signal_setup import platforms
from signal_setup.autostart.scheduler import AutostartRefused

MIN_INTERVAL_MINUTES = 5
MAX_INTERVAL_MINUTES = 1440
MAX_DAILY_TIMES = 6

LOGON, DAILY, INTERVAL, OTHER = "logon", "daily", "interval", "other"
# Task Scheduler trigger types (TASK_TRIGGER_*) this reads.
_TRIGGER_TIME, _TRIGGER_DAILY, _TRIGGER_LOGON = 1, 2, 9

# re.ASCII: \d would also match other scripts' digits.
_CLOCK = re.compile(r"([01]\d|2[0-3]):([0-5]\d)", re.ASCII)
_INTERVAL = re.compile(r"(\d+)min", re.ASCII)
_DURATION = re.compile(r"P(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?)?", re.ASCII)
_CALENDAR = re.compile(r"\*-\*-\* ([01]\d|2[0-3]):([0-5]\d)(?::00)?", re.ASCII)
_UNIT_SPAN = re.compile(r"(\d+)\s*(min|m|h)", re.ASCII)


def _other() -> dict:
    return {"kind": OTHER}


def _local_clock(start: str) -> str | None:
    """A StartBoundary as local "HH:MM": naive stays as written, an offset or Z converts."""
    try:
        moment = datetime.fromisoformat(start)
    except ValueError:
        return None
    if moment.tzinfo is not None:
        moment = moment.astimezone()
    return moment.strftime("%H:%M")


def _duration_minutes(text: str | None) -> int | None:
    """Whole minutes in an ISO 8601 duration like PT10M, PT1H30M or P1D; None otherwise."""
    match = _DURATION.fullmatch(text or "")
    if not match or not any(match.groups()):
        return None
    days, hours, minutes = (int(g or 0) for g in match.groups())
    return days * 1440 + hours * 60 + minutes


def when_from_windows(triggers: list[dict]) -> dict | None:
    """The `when` of a Task Scheduler task from its list script's triggers (each
    {type, start, every, days}). No triggers at all reads as other."""
    types = {t.get("type") for t in triggers}
    if types == {_TRIGGER_LOGON}:
        return {"kind": LOGON}
    if types == {_TRIGGER_DAILY} and all(t.get("days") in (None, 1) for t in triggers):
        clocks = [_local_clock(t.get("start") or "") for t in triggers]
        if None not in clocks:
            return {"kind": DAILY, "times": sorted(set(clocks))}
    if types == {_TRIGGER_TIME} and len(triggers) == 1:
        minutes = _duration_minutes(triggers[0].get("every"))
        if minutes:
            return {"kind": INTERVAL, "minutes": minutes}
    return _other()


def _span_minutes(text: str) -> int | None:
    """systemd's OnUnitActiveSec value ("10min", "1h") in minutes; None if it isn't one."""
    match = _UNIT_SPAN.fullmatch(text.strip())
    if not match:
        return None
    return int(match.group(1)) * (60 if match.group(2) == "h" else 1)


def when_from_timer_file(text: str | None) -> dict:
    """The `when` of a systemd unit from its .timer file text (None: a service without a
    timer, which starts at logon)."""
    if text is None:
        return {"kind": LOGON}
    lines = [line.partition("=") for line in text.splitlines()]
    spans = [v for k, _, v in lines if k.strip() == "OnUnitActiveSec"]
    calendars = [v.strip() for k, _, v in lines if k.strip() == "OnCalendar"]
    if len(spans) == 1 and not calendars and _span_minutes(spans[0]):
        return {"kind": INTERVAL, "minutes": _span_minutes(spans[0])}
    matches = [_CALENDAR.fullmatch(c) for c in calendars]
    if calendars and not spans and all(matches):
        return {"kind": DAILY, "times": sorted({f"{m[1]}:{m[2]}" for m in matches})}
    return _other()


def _change_place() -> str:
    return "its systemd timer" if platforms.current() == platforms.LINUX else "Task Scheduler"


def _daily_times(text: str) -> list[str]:
    """`text` ("07:00,19:00") as sorted HH:MM times. Raises AutostartRefused."""
    times = [part.strip() for part in text.split(",")]
    ok = (
        all(_CLOCK.fullmatch(t) for t in times)
        and len(set(times)) == len(times)
        and len(times) <= MAX_DAILY_TIMES
    )
    if not ok:
        raise AutostartRefused(
            "this task runs daily; give one or more times like 07:00 or 07:00,19:00"
            f" (24-hour HH:MM, up to {MAX_DAILY_TIMES}, none twice)"
        )
    return sorted(times)


def _interval_minutes(text: str) -> int:
    """`text` ("15min") as minutes. Raises AutostartRefused."""
    match = _INTERVAL.fullmatch(text.strip())
    if not match or not MIN_INTERVAL_MINUTES <= int(match[1]) <= MAX_INTERVAL_MINUTES:
        raise AutostartRefused(
            f"this task repeats; give an interval like 10min "
            f"({MIN_INTERVAL_MINUTES} to {MAX_INTERVAL_MINUTES} minutes)"
        )
    return int(match[1])


def parse_when(text: str, current: dict | None) -> tuple[str, list[str] | int]:
    """Check `--when` against the task's current kind.

    Returns ("daily", ["07:00", ...]) or ("interval", minutes).
    Raises:
        AutostartRefused: the text doesn't fit the task's kind, or the task has no time
            setup can change (the reason, in words).
    """
    kind = (current or {}).get("kind", OTHER)
    if kind == DAILY:
        return DAILY, _daily_times(text)
    if kind == INTERVAL:
        return INTERVAL, _interval_minutes(text)
    if kind == LOGON:
        raise AutostartRefused("this task starts at logon, so it has no time to change")
    raise AutostartRefused(
        f"this task's trigger isn't one setup can change; change it in {_change_place()}"
    )
