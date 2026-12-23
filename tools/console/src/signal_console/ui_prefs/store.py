"""The page's UI choices, in .state/ui.json (plan D2): which usage windows the header shows.

`usageWindows` lists them (`fiveHour`, `sevenDay`; empty shows nothing about usage). An old
file may still hold a `ui` key from the retired shell flag; it is ignored and the next save
drops it.
"""

from pathlib import Path
from typing import Any

from signal_console.state_files import read_json, write_json

UI_FILE = "ui.json"
USAGE_WINDOWS = ("fiveHour", "sevenDay")


class UiPrefsError(ValueError):
    """The choice asked for isn't valid (an unknown usage window)."""


def default_ui_prefs() -> dict[str, Any]:
    """Both usage windows shown."""
    return {"usageWindows": list(USAGE_WINDOWS)}


def load_ui_prefs(path: Path) -> dict[str, Any]:
    """The saved `{usageWindows}`, or the defaults when the file is missing or invalid.

    Args:
        path: The ui.json file.
    """
    saved = read_json(path) or {}
    try:
        return _check(default_ui_prefs() | saved)
    except UiPrefsError:
        return default_ui_prefs()


def save_ui_prefs(path: Path, body: dict[str, Any]) -> dict[str, Any]:
    """Check and save the usage windows; a body without them keeps the saved ones.

    Args:
        path: The ui.json file.
        body: `{usageWindows?}` from the request; any other key (`ui` included) is ignored.

    Returns:
        What was saved.

    Raises:
        UiPrefsError: usageWindows not a list of known windows.
        OSError: The file couldn't be written.
    """
    changes = {"usageWindows": body["usageWindows"]} if "usageWindows" in body else {}
    prefs = _check(load_ui_prefs(path) | changes)
    write_json(path, prefs)
    return prefs


def _check(prefs: dict[str, Any]) -> dict[str, Any]:
    """`{usageWindows}` alone (an old `ui` key is dropped), windows deduped in their fixed order.

    Raises:
        UiPrefsError: usageWindows not a list of known windows.
    """
    windows = prefs.get("usageWindows")
    if not isinstance(windows, list) or not all(
        isinstance(window, str) and window in USAGE_WINDOWS for window in windows
    ):
        raise UiPrefsError(f"usageWindows must be a list of {', '.join(USAGE_WINDOWS)}")
    return {"usageWindows": [window for window in USAGE_WINDOWS if window in windows]}
