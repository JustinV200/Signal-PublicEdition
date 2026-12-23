"""Asks the usage tool whether new managers may start (spec 7.1), through `usage check --json`.

The rules (freshness, cost pacing, the override) live in the usage tool; this only runs
its CLI and reads the verdict, so the tools stay standalone. `--refresh` makes the tool
poll `claude -p /usage` when its newest reading is stale. When the tool can't run or
answers nonsense the guard fails closed (a pause with that reason), like the scheduler's;
`force=true` is the override.
"""

import json
import logging
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from claude_sessions.config import Settings
from claude_sessions.daemon.usage_report import run_usage_command

logger = logging.getLogger(__name__)

# Under the IPC client's 30 s reply timeout, so main never times out while the daemon still
# creates the manager. A slow `/usage` poll fails closed as "unavailable"; the usage process
# keeps polling, so a retry finds a fresh reading.
CHECK_TIMEOUT_S = 25.0
GO = "go"
PAUSE = "pause"
UNAVAILABLE = "unavailable"
UNAVAILABLE_REASON = (
    "couldn't ask the usage tool ({why}), so usage is unknown; start it anyway with "
    "force=true, or fix usage with `setup run usage`"
)


@dataclass(frozen=True)
class UsageLimits:
    """The percentages at or over which a window blocks new managers."""

    five_hour_pct: float
    weekly_pct: float


def usage_limits(settings: Settings, cap: float | str | None) -> UsageLimits:
    """The limits to check with: the owner's cap (a percent) replaces both settings."""
    if isinstance(cap, int | float):
        whole = int(cap)  # The usage CLI takes whole percents only.
        return UsageLimits(whole, whole)
    return UsageLimits(settings.usage_five_hour_pct, settings.usage_weekly_pct)


@dataclass(frozen=True)
class UsageVerdict:
    """The usage tool's answer.

    Attributes:
        is_pause: New managers should wait.
        code: The tool's reason code ("ok", "over_limit", "unknown", "cost"), or
            "unavailable" when the tool couldn't be asked.
        reason: The tool's words for the owner; "" when it says go.
        windows: The tool's reading of each plan window; empty when it couldn't be asked.
    """

    is_pause: bool
    code: str
    reason: str
    windows: Mapping[str, Any] = field(default_factory=dict)


# Runs `usage check` and returns its stdout; tests pass a fake.
RunUsageCheck = Callable[[UsageLimits], Awaitable[bytes]]


async def run_usage_check(limits: UsageLimits) -> bytes:
    """Run `usage check --json --refresh` with the limits and return its stdout.

    Raises:
        RuntimeError: It exited non-zero.
        TimeoutError: It took longer than CHECK_TIMEOUT_S.
        OSError: It couldn't be started.
    """
    args = [
        "check", "--json", "--refresh",
        "--five-hour-pct", f"{limits.five_hour_pct:g}",
        "--weekly-pct", f"{limits.weekly_pct:g}",
    ]  # fmt: skip
    return await run_usage_command(args, b"", CHECK_TIMEOUT_S)


async def check_usage(limits: UsageLimits, run: RunUsageCheck = run_usage_check) -> UsageVerdict:
    """Ask the usage tool for its verdict.

    Args:
        limits: Per-window block percentages, passed to the tool.
        run: Runs the CLI (tests pass a fake).

    Returns:
        The verdict; a pause with code "unavailable" when the usage tool can't run or
        answers badly (logged).
    """
    try:
        result = json.loads(await run(limits))
        if result["verdict"] not in (GO, PAUSE):
            raise ValueError(f"unknown verdict {result['verdict']!r}")
        return UsageVerdict(
            is_pause=result["verdict"] == PAUSE,
            code=str(result["code"]),
            reason=str(result["reason"]),
            windows=result["windows"] if isinstance(result.get("windows"), dict) else {},
        )
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError, TypeError) as error:
        logger.warning(
            "The usage check failed (%s: %s); the usage guard pauses new managers",
            type(error).__name__,
            error,
        )
        return UsageVerdict(
            True, UNAVAILABLE, UNAVAILABLE_REASON.format(why=str(error) or type(error).__name__)
        )
