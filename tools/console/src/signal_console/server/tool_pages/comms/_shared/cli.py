"""Run one of the comms tools' command lines for a provider (mail, calendar, rcs, mail-digest).

All four CLIs are named after their folder under tools/, so a provider says only the
arguments. Providers call `cli.run(...)` through this module so a test patches it once.
"""

import re

from signal_console.server.tool_pages.frame import (
    CliResult,
    last_line,
    run_tool_cli,
    tool_argv,
)

# A CLI starts its error lines with `<tool>: ` or `<tool>: error: `; the page shows what follows.
_ERROR_LEAD = re.compile(r"^[a-z-]+: (?:error: )?")
NOTHING_PRINTED = "it printed nothing"


async def run(project: str, *args: str, timeout_s: float | None = None) -> CliResult:
    """`<project> <args>` from tools/<project>'s own environment.

    Args:
        project: The tool's folder (and console script) name.
        args: The command's arguments (an argv list, never a shell string).
        timeout_s: How long to wait before killing it (the frame's 20 s when omitted).

    Raises:
        ToolReadError: uv isn't installed, or the command didn't answer in time.
    """
    argv = tool_argv(project, project, *args)
    if timeout_s is None:
        return await run_tool_cli(argv)
    return await run_tool_cli(argv, timeout_s=timeout_s)


def error_words(result: CliResult) -> str:
    """The CLI's last error line without its `<tool>: error: ` lead."""
    line = last_line(result.stderr) or last_line(result.stdout) or NOTHING_PRINTED
    return _ERROR_LEAD.sub("", line)
