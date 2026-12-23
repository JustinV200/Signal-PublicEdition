"""A tool page's Settings part: `setup config <tool> --list` to read, `--set` to save.

Both go through the setup CLI (which owns every schema and check), built by
`setup_cli.build_call` so the tool id and the setting ids and values are checked the same
way as the wizard's. Nothing here knows a setting.
"""

from typing import Any

from signal_console.setup_cli import SetupCall, SetupRunner, build_call
from signal_console.tool_switches import SetupFailed, parse_json_output

# setup's exit codes for `config`: 1 means some values were refused (its JSON says which),
# 2 means a usage error such as a tool with no settings.
EXIT_REFUSED = 1
EXIT_USAGE = 2
NO_SETTINGS_WORDS = "has no settings"


async def _run(runner: SetupRunner, call: SetupCall) -> tuple[int, list[str]]:
    """Run `call`; its exit code and every output line."""
    lines: list[str] = []

    async def collect(line: str) -> None:
        lines.append(line)

    return await runner.run(call, collect), lines


def _last_line(lines: list[str]) -> str:
    return next((line for line in reversed(lines) if line.strip()), "setup printed nothing")


async def read_settings(runner: SetupRunner, tool: str) -> list[dict[str, Any]]:
    """The tool's settings rows as setup prints them; `[]` for a tool with no settings.

    Raises:
        SetupFailed: setup failed for any other reason (its last line is the reason).
        SetupRequestError: `tool` isn't a tool id.
    """
    code, lines = await _run(runner, build_call({"command": "config", "tool": tool}))
    if code == EXIT_USAGE and NO_SETTINGS_WORDS in _last_line(lines):
        return []
    if code != 0:
        raise SetupFailed(_last_line(lines))
    rows = parse_json_output(lines)
    if not isinstance(rows, list):
        raise SetupFailed("setup config didn't print a list")
    return rows


async def save_settings(runner: SetupRunner, tool: str, values: dict[str, str]) -> dict[str, Any]:
    """Save `{setting id: text}`; setup's own JSON (`set`, `errors`, `reruns`, ...) as is.

    Exit 0 (all saved) and exit 1 (some refused) both print that JSON.

    Raises:
        SetupBusy: another setup command that writes is running.
        SetupFailed: setup failed or printed no JSON.
        SetupRequestError: the tool id, a setting id or a value is malformed.
    """
    call = build_call({"command": "config", "tool": tool, "set": values})
    code, lines = await _run(runner, call)
    if code not in (0, EXIT_REFUSED):
        raise SetupFailed(_last_line(lines))
    result = parse_json_output(lines)
    if not isinstance(result, dict):
        raise SetupFailed("setup config didn't print a result")
    return result
