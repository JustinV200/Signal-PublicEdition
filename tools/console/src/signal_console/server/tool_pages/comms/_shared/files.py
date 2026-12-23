"""Small, forgiving file reads for the comms providers (a tool's own state files).

A missing file is normal (a tool never run); an unreadable one is a read error for the
page, or just "not there" for the facts a page can do without.
"""

import json
import tomllib
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from signal_console.server.tool_pages.frame import ToolReadError, clean_text


def read_json(path: Path) -> Any | None:
    """The file's JSON, or None when the file is missing.

    Raises:
        ToolReadError: The file exists but isn't readable JSON.
    """
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as error:
        raise ToolReadError(f"{path.name} couldn't be read") from error


def read_json_or_none(path: Path) -> Any | None:
    """The file's JSON, or None when it is missing or unreadable (for facts the page can skip)."""
    try:
        return read_json(path)
    except ToolReadError:
        return None


def toml_value(path: Path, dotted: str, default: Any) -> Any:
    """The value at `dotted` (`send.confirm`) in a TOML file.

    Returns `default` when the file, the key or the TOML is missing or bad, or the value's
    type isn't the default's (a hand edit gone wrong never reaches the page).
    """
    try:
        value: Any = tomllib.loads(path.read_text(encoding="utf-8"))
        for part in dotted.split("."):
            value = value[part]
    except (OSError, ValueError, KeyError, TypeError):
        return default
    return value if type(value) is type(default) else default


def repo_path(path: Path, repo_root: Path) -> str:
    """`path` as shown on a page: relative to the repo with `/`, else as given."""
    try:
        return path.relative_to(repo_root).as_posix()
    except ValueError:
        return str(path)


LINE_END = "\r\n"


def tail(path: Path, count: int, limit: int = 300) -> list[str]:
    """The last `count` lines of a text file, each cleaned and cut to `limit`.

    Returns [] when the file is missing or unreadable. A log may quote model or mail text,
    so every line goes through `clean_text`.
    """
    try:
        with path.open(encoding="utf-8", errors="replace") as handle:
            return [
                clean_text(line.rstrip(LINE_END), limit) for line in deque(handle, maxlen=count)
            ]
    except OSError:
        return []


def mtime_iso(path: Path) -> str | None:
    """When the file last changed, as a local ISO time; None when it isn't there."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat()
    except OSError:
        return None


def iso_from_unix(seconds: object) -> str | None:
    """Unix seconds as a local ISO time; None for anything that isn't a number."""
    if isinstance(seconds, bool) or not isinstance(seconds, int | float):
        return None
    try:
        return datetime.fromtimestamp(seconds).astimezone().isoformat()
    except (OverflowError, OSError, ValueError):
        return None
