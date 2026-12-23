"""Facts: what the guards need to know about the world right now, asked for only when needed.

Sleep comes from `sleepmode status --json` ({"asleep": bool, ...}), away mode from `brief
away status --json` ({"away_mode": bool, ...}) and usage from
`usage check --json --refresh`. Each is asked at most once per Facts (one daemon tick),
since every ask starts a process.
"""

import json
from collections.abc import Callable
from datetime import datetime
from typing import Any

from signal_scheduler.client import ToolCliError, ToolRunner
from signal_scheduler.config import Settings
from signal_scheduler.guards.usage import near_usage_limit


class FactError(RuntimeError):
    """A fact couldn't be found out; the message says why in words."""


class Facts:
    """Lazy, cached answers for one tick."""

    def __init__(self, run_tool: ToolRunner, settings: Settings, now: datetime) -> None:
        """Args: run_tool: runs other tools' CLIs; settings: the usage limits; now: the
        tick's time."""
        self._run_tool = run_tool
        self._settings = settings
        self._now = now
        self._answers: dict[str, Any] = {}

    def is_asleep(self) -> bool:
        """True while sleep mode is on. Raises FactError if sleepmode can't say."""
        return self._ask("asleep", lambda: self._flag("sleepmode", ["status"], "asleep"))

    def is_away(self) -> bool:
        """True while away mode is on. Raises FactError if the brief can't say."""
        return self._ask("away", lambda: self._flag("brief", ["away", "status"], "away_mode"))

    def usage_near_limit(self) -> str | None:
        """Words for why agent runs must wait on usage (pause, unknown), or None on go."""
        return self._ask(
            "usage", lambda: near_usage_limit(self._run_tool, self._settings, self._now)
        )

    def _ask(self, key: str, find: Callable[[], Any]) -> Any:
        # Errors are cached too, so a tool that's down is asked once per tick, not per item.
        if key not in self._answers:
            try:
                self._answers[key] = find()
            except FactError as error:
                self._answers[key] = error
        answer = self._answers[key]
        if isinstance(answer, FactError):
            raise answer
        return answer

    def _flag(self, tool: str, args: list[str], field: str) -> bool:
        """The yes/no `field` of `<tool> <args> --json`'s answer.

        Raises:
            FactError: The command failed or its answer has no yes/no `field`.
        """
        try:
            result = self._run_tool(tool, [*args, "--json"])
        except ToolCliError as error:
            raise FactError(f"couldn't ask {tool}: {error}") from error
        if not result.is_ok:
            raise FactError(f"{tool} said: {result.stderr.strip() or 'nothing'}")
        try:
            value = json.loads(result.stdout).get(field)
        except (ValueError, AttributeError):
            value = None
        if not isinstance(value, bool):
            raise FactError(f"{tool} gave no {field} answer")
        return value
