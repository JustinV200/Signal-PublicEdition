"""What the page's write routes share: running a write, shaping the item, tool actions.

Every write goes through `scheduler_write`, which carries the token (see `_cli`). Owner and
creator are the server's, never the page's: an add or test run forces `owner: "owner"`, an
edit drops any `owner` sent, and `--creator page` is always passed.
"""

from typing import Any

from signal_console.server.tool_pages.frame import (
    TOOL_CLI_TIMEOUT_S,
    ToolReadError,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.server.tool_pages.schedule._cli import SchedulerCall, run_scheduler

OWNER = "owner"


async def scheduler_write(
    args: tuple[str, ...], stdin: object = None, timeout_s: float = TOOL_CLI_TIMEOUT_S
) -> dict:
    """Run a scheduler write (token and `--creator page` added) and return its JSON reply.

    Raises:
        ToolReadError: See `run_scheduler`.
    """
    return await run_scheduler(SchedulerCall(args, stdin, True, timeout_s))


def page_item(item: dict, *, is_edit: bool) -> dict:
    """The item to send. Add and test: no null keys, `owner` forced. Edit: no `owner`; nulls
    stay (they remove a field)."""
    if is_edit:
        return {key: value for key, value in item.items() if key != "owner"}
    return {**{key: value for key, value in item.items() if value is not None}, "owner": OWNER}


async def _run_tool_schedules(tool: str, *args: str) -> None:
    """`<tool> schedules <args>`; a non-zero exit raises with the tool's last line."""
    result = await run_tool_cli(tool_argv(tool, tool, "schedules", *args))
    if result.code != 0:
        line = last_line(result.stderr) or last_line(result.stdout) or "it printed nothing"
        raise ToolReadError(line.removeprefix(f"{tool}: "))


async def tool_action(tool: str, schedule_id: str, action: str) -> None:
    """`<tool> schedules <action> <id>`.

    Raises:
        ToolReadError: It failed (the tool's last line, minus its `<tool>: ` lead) or timed out.
    """
    await _run_tool_schedules(tool, action, schedule_id)


async def tool_set(
    tool: str, schedule_id: str, when: str | None, options: dict[str, bool | int | str]
) -> None:
    """`<tool> schedules set <id> [--when=<when>] [--<name>=<value>...]`.

    Always the `=` form, so a value can never be read as a flag. Bools go as true/false.
    The caller has checked `when` and every option (see `_ids`).

    Raises:
        ToolReadError: It failed (the tool's last line) or timed out.
    """
    flags = [f"--when={when}"] if when is not None else []
    for name, value in options.items():
        text = str(value).lower() if isinstance(value, bool) else str(value)
        flags.append(f"--{name}={text}")
    await _run_tool_schedules(tool, "set", schedule_id, *flags)


def item_label(reply: dict[str, Any], fallback: str) -> str:
    """The reply item's name, else `fallback` (for the activity row; never its id)."""
    item = reply.get("item")
    item = item if isinstance(item, dict) else {}
    return str(item.get("name") or fallback)
