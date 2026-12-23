"""The Show tab switches the owner has touched, in .state/tool-switches.json.

The file is `{tool: {"showTab": bool, "touched": true}}`. A default (defaults.py)
applies until the owner flips that tool's switch; after that the saved choice sticks.
"""

from pathlib import Path

from signal_console.state_files import read_json, write_json
from signal_console.tool_switches.defaults import SHOW_TAB_DEFAULTS

TOOL_SWITCHES_FILE = "tool-switches.json"


def show_tab(path: Path, tool: str) -> bool:
    """The tool's Show tab: the saved choice once touched, else its default (False if none)."""
    entry = (read_json(path) or {}).get(tool)
    if isinstance(entry, dict) and entry.get("touched") is True:
        return entry.get("showTab") is True
    return SHOW_TAB_DEFAULTS.get(tool) is True


def set_show_tab(path: Path, tool: str, is_on: bool) -> None:
    """Save the owner's Show tab choice for `tool` (it is touched from now on).

    Raises:
        OSError: The file couldn't be written.
    """
    saved = read_json(path) or {}
    saved[tool] = {"showTab": is_on, "touched": True}
    write_json(path, saved)
