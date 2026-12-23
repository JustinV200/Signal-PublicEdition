"""The page's writes to setup's scheduled tasks (`setup autostart <tool> ...`).

Setup is the one that changes a Task Scheduler entry or systemd timer, so the page asks it.
Every write is exclusive (one at a time, `SetupBusy` otherwise); the caller drops the status
cache afterwards so the next read shows the change.
"""

from typing import Any

from signal_console.setup_cli import SetupRunner
from signal_console.tool_switches import run_setup_write

# The page's action words -> setup's (Pause is `off`, Resume is `on`).
SETUP_ACTIONS = {"pause": "off", "resume": "on", "remove": "remove"}


async def setup_autostart(runner: SetupRunner, args: list[str]) -> dict[str, Any]:
    """`setup autostart <args>` and its JSON row (with `messages`).

    Raises:
        SetupFailed: setup refused or printed no JSON (its last line is the reason).
        SetupBusy: Another setup command that writes is running.
    """
    reply = await run_setup_write(runner, ["autostart", *args])
    return reply if isinstance(reply, dict) else {}
