"""Read the model settings file for /api/state, so Settings shows it with the daemon down.

The sessions daemon reads the same file (claude_sessions/models/choices.py); its rules are
repeated here because tools stay standalone. A missing file is the defaults; an unreadable
one is the defaults with `is_unreadable`; one bad field falls back by itself.
"""

import json
from pathlib import Path
from typing import Any

from signal_jsonstate import read_bytes_retrying

VERSION = 1
STYLES = ("best", "balanced", "saver")
ROLES = ("orchestration", "planning", "building", "reviewing", "design")
SOURCES = ("claude", "codex", "local")
NO_CAP = "none"
MIN_CAP, MAX_CAP = 1, 100
DEFAULT_LOCAL_URL = "http://127.0.0.1:11434"


def default_settings() -> dict[str, Any]:
    """What a missing file means, in the file's own shape."""
    return {
        "version": VERSION,
        "style": "balanced",
        "sources": {name: name == "claude" for name in SOURCES},
        "usage_cap": None,
        "roles": dict.fromkeys(ROLES),
        "trials": {},
        "local": {"base_url": DEFAULT_LOCAL_URL},
        "abliterated": {},
    }


def load_file(path: Path) -> dict[str, Any] | None:
    """The file's object; None when there is no file.

    Raises:
        OSError: It couldn't be read.
        ValueError: It isn't a version 1 settings file.
    """
    try:
        data = json.loads(read_bytes_retrying(path))
    except FileNotFoundError:
        return None
    except RecursionError as error:  # deep nesting overflows the parser
        raise ValueError("too deeply nested") from error
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise ValueError(f"not a version {VERSION} settings file")
    return data


def settings_block(path: Path) -> dict[str, Any]:
    """The `models.settings` block of /api/state: the file's shape plus `is_unreadable`."""
    try:
        data = load_file(path)
    except (OSError, ValueError):
        return default_settings() | {"is_unreadable": True}
    return _checked(data or {}) | {"is_unreadable": False}


def _checked(data: dict) -> dict[str, Any]:
    """`data` over the defaults, field by field, keeping only usable values."""
    result = default_settings()
    if data.get("style") in STYLES:
        result["style"] = data["style"]
    sources = _table(data, "sources")
    for name in SOURCES:
        value = sources.get(name, result["sources"][name])
        # A bad value counts as off, except Claude, which stays on.
        result["sources"][name] = value if isinstance(value, bool) else name == "claude"
    if _is_cap(data.get("usage_cap")):
        result["usage_cap"] = data.get("usage_cap")
    roles = _table(data, "roles")
    result["roles"] = {role: _text_or_none(roles.get(role)) for role in ROLES}
    result["trials"] = {
        role: trial for role, trial in _table(data, "trials").items() if _is_trial(trial)
    }
    url = _table(data, "local").get("base_url")
    result["local"]["base_url"] = _text_or_none(url) or DEFAULT_LOCAL_URL
    result["abliterated"] = _table(data, "abliterated")
    if _marks_are_lost(data.get("abliterated")):
        result["sources"]["local"] = False  # As the daemon reads it.
    return result


def _marks_are_lost(value: object) -> bool:
    """The abliterated table or its `marked` list can't be read."""
    if value is None:
        return False
    marked = value.get("marked", []) if isinstance(value, dict) else None
    if not isinstance(marked, list):
        return True
    return not all(isinstance(m, str) and m.startswith("local/") for m in marked)


def _table(data: dict, key: str) -> dict:
    value = data.get(key)
    return value if isinstance(value, dict) else {}


def _text_or_none(value: object) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _is_cap(value: object) -> bool:
    if value is None or value == NO_CAP:
        return True
    return type(value) in (int, float) and MIN_CAP <= value <= MAX_CAP


def _is_trial(value: object) -> bool:
    keys = ("model", "passed_on")
    return isinstance(value, dict) and all(_text_or_none(value.get(k)) for k in keys)
