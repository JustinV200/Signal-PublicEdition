"""The Sleep mode page's data: `sleepmode status --json` plus what the lighting files say.

`view` runs the status CLI (the only process: no OpenRGB connection, no display call, nothing
written), adds `lights` from `_sleep_lights` and writes `slept`, `woke` and `note` activity rows
by diffing against the last view it served (the first read is the baseline). `advanced` is the
state and log paths, the projector match, and the last served wake time and keeper (the Advanced
slot gets no view data).
"""

import json
import os
from typing import Any

from signal_console.server.tool_pages.frame import (
    ProviderContext,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.hardware._sleep_lights import (
    read_lights,
    read_projector_match,
)
from signal_console.server.tool_pages.hardware._sleep_rows import sleep_rows

PROJECT = "sleepmode"
STATE_FOLDER = "tools/sleepmode/.state"
CONFIG_PATH = "tools/sleepmode/sleepmode.toml"
WHITEBOARD_CONFIG = "tools/whiteboard/whiteboard.toml"
STATUS_FIX = "Run sleepmode wake in a terminal; it rewrites the state file."
# The CLI prefixes its refusals with this.
CLI_PREFIX = "sleepmode: "


def _failure_words(code: int, stderr: str) -> str:
    """The `sleepmode: ` line of stderr without its prefix, else its last line."""
    line = next((x for x in reversed(stderr.splitlines()) if x.startswith(CLI_PREFIX)), None)
    return (line or last_line(stderr) or f"sleepmode status exited {code}").removeprefix(CLI_PREFIX)


class SleepmodeProvider:
    """Provides the Sleep mode page."""

    tool = PROJECT

    def __init__(self) -> None:
        # The last status served (None until the first read): the baseline for activity rows.
        self._last: dict[str, Any] | None = None

    async def view(self, ctx: ProviderContext) -> dict[str, Any]:
        """`status --json`'s object plus `lights`.

        Raises:
            ToolReadError: The command failed or printed no JSON object. It carries no
                `command`: pasted blind, `sleepmode wake` would wake the screens.
        """
        result = await run_tool_cli(tool_argv(PROJECT, PROJECT, "status", "--json"))
        try:
            status = json.loads(result.stdout) if result.code == 0 else None
        except ValueError:
            status = None
        if not isinstance(status, dict):
            words = (
                _failure_words(result.code, result.stderr)
                if result.code
                else "sleepmode status printed no state"
            )
            raise ToolReadError(f"the state couldn't be read: {words}", STATUS_FIX)
        if self._last is not None:
            for kind, text in sleep_rows(self._last, status):
                ctx.activity.record(kind, text)
        self._last = status
        return {**status, "lights": read_lights(ctx.repo_root / CONFIG_PATH, os.environ)}

    async def advanced(self, ctx: ProviderContext) -> dict[str, Any]:
        """The Advanced facts: paths, the projector match and the last served wake state."""
        match, source = read_projector_match(ctx.repo_root / WHITEBOARD_CONFIG)
        last = self._last or {}
        return {
            "state_file": f"{STATE_FOLDER}/state.json",
            "log": f"{STATE_FOLDER}/sleepmode.log",
            "projector_match": match,
            "projector_match_from": source,
            "asleep": last.get("asleep"),
            "wake_at": last.get("wake_at"),
            "keeper_running": last.get("keeper_running"),
        }


PROVIDER = SleepmodeProvider()
