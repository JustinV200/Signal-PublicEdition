"""The usage page's guard line: `usage check --json`, trimmed, cached for 30 seconds.

Never `--refresh`: opening the page must not start a `claude /usage` poll (the console's
own timer does that). A failure gives None, which the page words as "couldn't ask".
"""

import asyncio
import json
import time
from collections.abc import Callable
from typing import Any

from signal_console.server.tool_pages.frame import ToolReadError, run_tool_cli, tool_argv

GUARD_CACHE_S = 30.0
_POLL_KEYS = ("polled_at", "error", "error_at", "note")
_GUARD_KEYS = ("pause_when_unknown", "daily_cost_usd", "settings_problem")


class GuardReader:
    """Asks the usage tool for its verdict, at most once per `GUARD_CACHE_S`."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._cached: dict[str, Any] | None = None
        self._read_at = float("-inf")
        self._lock = asyncio.Lock()

    async def read(self) -> dict[str, Any] | None:
        """The trimmed verdict, or None when the tool didn't answer (a failure is cached too)."""
        async with self._lock:  # concurrent page reads share one `usage check`
            if self._clock() - self._read_at < GUARD_CACHE_S:
                return self._cached
            self._cached = await _ask()
            self._read_at = self._clock()
            return self._cached


async def _ask() -> dict[str, Any] | None:
    try:
        result = await run_tool_cli(tool_argv("usage", "usage", "check", "--json"))
        payload = json.loads(result.stdout) if result.code == 0 else None
    except (ToolReadError, ValueError):
        return None
    return _trim(payload) if isinstance(payload, dict) else None


def _pick(raw: Any, keys: tuple[str, ...]) -> dict[str, Any]:
    source = raw if isinstance(raw, dict) else {}
    return {key: source.get(key) for key in keys}


def _trim(payload: dict[str, Any]) -> dict[str, Any]:
    """Only the fields the page words (the rest of the verdict stays in the tool)."""
    return {
        "verdict": payload.get("verdict"),
        "reason": payload.get("reason") or "",
        "cost_today_usd": payload.get("cost_today_usd"),
        "guard": _pick(payload.get("guard"), _GUARD_KEYS),
        "cli_poll": _pick(payload.get("cli_poll"), _POLL_KEYS),
    }
