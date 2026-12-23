"""The Claude plan and how much of the 5-hour and weekly windows is left.

Part of membership/report/collect. `claude auth status` also prints the email, organisation and
ids: only the plan name is taken from it, and the rest is never kept, logged or raised.
"""

import math
from typing import Any

from signal_rooms.membership.report.collect.run import run_json, tool_command

_USAGE_TIMEOUT_S = 30.0
_AUTH_TIMEOUT_S = 10.0
_PCT_STEP = 5  # headroom is rounded down to this


def claude_info() -> dict[str, Any]:
    """`{"plan", "five_hour_left_pct", "weekly_left_pct"}`; unknown is None."""
    usage = run_json(tool_command("usage", "check", "--json"), _USAGE_TIMEOUT_S)
    windows = usage.get("windows") if isinstance(usage, dict) else None
    windows = windows if isinstance(windows, dict) else {}
    return {
        "plan": _plan_name(),
        "five_hour_left_pct": _left_pct(windows.get("five_hour")),
        "weekly_left_pct": _left_pct(windows.get("seven_day")),
    }


def _plan_name() -> str | None:
    """The plan tier (else the subscription type). Nothing else leaves this function."""
    status = run_json(["claude", "auth", "status"], _AUTH_TIMEOUT_S)
    if not isinstance(status, dict):
        return None
    plan = status.get("planTier") or status.get("subscriptionType")
    return plan if isinstance(plan, str) else None


def _left_pct(window: Any) -> int | None:
    """What's left of one window, rounded down to 5."""
    used = window.get("used_pct") if isinstance(window, dict) else None
    if not isinstance(used, int | float) or isinstance(used, bool) or not math.isfinite(used):
        return None
    left = min(max(100 - used, 0), 100)
    return int(left // _PCT_STEP) * _PCT_STEP
