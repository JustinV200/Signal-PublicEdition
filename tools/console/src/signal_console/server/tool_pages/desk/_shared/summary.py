"""Read a tool command's summary line: the last stdout line, when it is a JSON object."""

import json
from typing import Any

from signal_console.server.tool_pages.frame import last_line


def parse_summary(stdout: str) -> dict[str, Any] | None:
    """The JSON object on the last non-empty line of `stdout`, or None when there isn't one."""
    try:
        summary = json.loads(last_line(stdout))
    except ValueError:
        return None
    return summary if isinstance(summary, dict) else None
