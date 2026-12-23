"""near_usage_limit: the usage tool's go/pause verdict, for runs that start agent work.

It asks `usage check --json --refresh` (the tool decides: limits, freshness, polling
/usage when the reading is stale). A pause or an unknown verdict skips the run with the
tool's words. If the usage tool can't be asked at all (missing, failing, no JSON) the
answer is unknown too, so agent runs fail closed. Non-agent runs never get here.

`usage_windows` and its helpers read `usage show` for the usage trigger only.
"""

import json
import logging
from datetime import datetime

from signal_scheduler.client import ToolCliError, ToolRunner
from signal_scheduler.config import Settings

log = logging.getLogger(__name__)

# Longer than usage's own 60 s /usage poll, so a slow poll finishes before we give up.
CHECK_TIMEOUT_S = 90.0

# (window key in the usage file, its name in words)
WINDOWS = (("five_hour", "5-hour"), ("seven_day", "weekly"))


class UsageUnreadable(RuntimeError):
    """`usage show` gave no usage state to read; the message says why in words."""


def near_usage_limit(run_tool: ToolRunner, settings: Settings, now: datetime) -> str | None:
    """Why agent runs must wait for usage, in words, or None when the tool says go.

    Args:
        run_tool: Runs `usage check`.
        settings: The limits (usage_five_hour_pct, usage_weekly_pct), passed to the tool.
        now: The current time (aware); unused, the usage tool keeps the clock.

    Returns:
        The tool's reason on a pause or unknown verdict; words saying the tool couldn't be
        asked when it fails; None on go.
    """
    argv = [
        "check", "--json", "--refresh",
        "--five-hour-pct", str(settings.usage_five_hour_pct),
        "--weekly-pct", str(settings.usage_weekly_pct),
    ]  # fmt: skip
    try:
        result = run_tool("usage", argv, CHECK_TIMEOUT_S)
    except ToolCliError as error:
        return _unasked(str(error))
    verdict = _verdict(result.stdout)
    if verdict is None:
        # `check` exits 1 on an unreadable state file and 2 on bad arguments.
        lines = [line for line in result.stderr.splitlines() if line.strip()]
        return _unasked(lines[-1].strip() if lines else "it gave no verdict")
    if verdict.get("verdict") == "go":
        return None
    return str(verdict.get("reason") or "the usage tool says to wait")


def _unasked(why: str) -> str:
    """The skip words for a usage tool that couldn't answer (logged; the run is held)."""
    log.warning("usage check failed (%s); the usage guard holds agent runs", why)
    return f"couldn't ask the usage tool ({why}), so usage is unknown"


def _verdict(text: str) -> dict | None:
    """The JSON object `usage check --json` printed, or None."""
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) and "verdict" in data else None


def usage_windows(run_tool: ToolRunner, now: datetime) -> dict[str, tuple[float, datetime]]:
    """Each current plan window's (used_pct, resets_at), by key ("five_hour", "seven_day").

    A window past its reset time is stale and left out, as is a malformed one. Only the
    usage trigger reads this now; it keeps its memory on UsageUnreadable, so a flaky read
    can't look like a drop under the limit.

    Raises:
        UsageUnreadable: `usage show` couldn't run, has no state yet or printed no JSON
            object.
    """
    state = _read_usage(run_tool)
    windows = {}
    for key, _ in WINDOWS:
        used, resets_at = _window(state.get(key))
        if used is not None and resets_at is not None and resets_at > now:
            windows[key] = (used, resets_at)
    return windows


def _read_usage(run_tool: ToolRunner) -> dict:
    """`usage show`'s state. Raises UsageUnreadable when there's none to read."""
    try:
        result = run_tool("usage", ["show"])
    except ToolCliError as error:
        raise UsageUnreadable(f"couldn't run usage show ({error})") from error
    if not result.is_ok:
        raise UsageUnreadable("usage show has no state yet")
    try:
        state = json.loads(result.stdout)
    except ValueError as error:
        raise UsageUnreadable("usage show printed no JSON") from error
    if not isinstance(state, dict):
        raise UsageUnreadable("usage show printed no JSON object")
    return state


def _window(window: object) -> tuple[float | None, datetime | None]:
    """(used_pct, resets_at) of one window; None parts when absent or malformed."""
    if not isinstance(window, dict):
        return None, None
    used = window.get("used_pct")
    if isinstance(used, bool) or not isinstance(used, int | float):
        return None, None
    try:
        resets_at = datetime.fromisoformat(str(window.get("resets_at")))
    except ValueError:
        return None, None
    # A naive time is the usage tool's local time.
    return float(used), resets_at if resets_at.tzinfo else resets_at.astimezone()
