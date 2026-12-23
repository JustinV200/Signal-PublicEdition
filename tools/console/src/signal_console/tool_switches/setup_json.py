"""Run the setup CLI for the switches and read the JSON it prints.

The switches only read `status --json` and `list`, and run `active <tool> on|off`
with fixed flags; the tool id is checked by shape first, so nothing is read as a flag.
"""

import json
from typing import Any

from signal_console.setup_cli import SetupCall, SetupRunner, check_registry_id

# `setup active` exit codes (tools/setup active/command.py): 3 means blocked_by names tools.
EXIT_BLOCKED = 3


class SetupFailed(RuntimeError):
    """A setup command failed or printed no JSON; the message is its last line, in its words."""


def parse_json_output(lines: list[str]) -> Any:
    """The first JSON document in the CLI's lines.

    The CLI prints indented JSON, a document starting with `{` or `[` at column 0; a
    program it ran may print plain lines first.

    Raises:
        SetupFailed: There is no JSON in the lines.
    """
    for index, line in enumerate(lines):
        if line.startswith(("{", "[")):
            try:
                return json.JSONDecoder().raw_decode("\n".join(lines[index:]))[0]
            except ValueError:
                break
    raise SetupFailed(_last_line(lines))


def _last_line(lines: list[str]) -> str:
    """The last non-empty line, or a stock sentence when the command printed nothing."""
    return next((line for line in reversed(lines) if line.strip()), "setup printed nothing")


async def _run(
    runner: SetupRunner, args: list[str], *, exclusive: bool, is_background: bool = False
) -> tuple[int, list[str]]:
    lines: list[str] = []

    async def collect(line: str) -> None:
        lines.append(line)

    call = SetupCall(args, exclusive=exclusive, is_background=is_background)
    return await runner.run(call, collect), lines


async def read_setup(runner: SetupRunner, args: list[str], *, is_background: bool = False) -> Any:
    """Run a read-only setup command (at below-normal priority when `is_background`) and
    return its JSON.

    Raises:
        SetupFailed: The command failed or printed no JSON.
    """
    code, lines = await _run(runner, args, exclusive=False, is_background=is_background)
    if code != 0:
        raise SetupFailed(_last_line(lines))
    return parse_json_output(lines)


async def run_setup_write(runner: SetupRunner, args: list[str]) -> Any:
    """Run a setup command that changes something (exclusive) and return its JSON.

    Raises:
        SetupFailed: The command failed or printed no JSON (its last line is the reason).
        SetupBusy: Another setup command that writes is running.
    """
    code, lines = await _run(runner, args, exclusive=True)
    if code != 0:
        raise SetupFailed(_last_line(lines))
    return parse_json_output(lines)


async def run_active(
    runner: SetupRunner, tool: str, *, turn_on: bool, with_needs: bool, with_dependents: bool
) -> dict[str, Any]:
    """`setup active <tool> on|off --json`, with the dependents flag only when allowed.

    Returns:
        setup's outcome: `{tool, active, switched, blocked_by, messages}`; `blocked_by`
        lists tools and nothing was changed.

    Raises:
        SetupFailed: setup refused or failed (its last line is the reason).
        SetupBusy: another setup command that writes is running.
    """
    args = ["active", check_registry_id({"tool": tool}, "tool"), "on" if turn_on else "off"]
    args += ["--json"]
    if turn_on and with_needs:
        args.append("--with-needs")
    if not turn_on and with_dependents:
        args.append("--with-dependents")
    code, lines = await _run(runner, args, exclusive=True)
    if code not in (0, EXIT_BLOCKED):
        raise SetupFailed(_last_line(lines))
    return parse_json_output(lines)
