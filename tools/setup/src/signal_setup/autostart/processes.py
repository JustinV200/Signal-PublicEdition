"""Spot a daemon that was started by hand, from the machine's process command lines.

Task Scheduler only counts a task's own instance as running, so a console or scheduler an
agent restarted by hand reads "not running". An Autostart entry's `process` markers (token
runs such as "signal_scheduler daemon") are matched against every command line instead.
Pure functions, no I/O: the command lines come from Scheduler.command_lines().
"""

from collections.abc import Sequence
from pathlib import PureWindowsPath


def command_tokens(command_line: str) -> list[str]:
    """A command line as lowercase tokens: quotes stripped, each reduced to its last path
    part, `.exe` dropped. A quoted C:/x/Scripts/console.exe followed by `serve --port 8790` gives
    ["console", "serve", "--port", "8790"]."""
    tokens = []
    for raw in command_line.split():
        name = PureWindowsPath(raw.replace('"', "")).name.lower()
        tokens.append(name.removesuffix(".exe"))
    return tokens


def is_started_by_hand(markers: Sequence[str], command_lines: Sequence[str]) -> bool:
    """True when some marker's tokens appear as one contiguous run in some command line.

    Matching whole tokens keeps `--port 8790` from matching `--port 87901`. An empty marker
    never matches.
    """
    wanted = [m.lower().split() for m in markers if m.split()]
    for line in command_lines:
        tokens = command_tokens(line)
        for marker in wanted:
            size = len(marker)
            if any(tokens[i : i + size] == marker for i in range(len(tokens) - size + 1)):
                return True
    return False
