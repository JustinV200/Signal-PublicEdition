"""The owner's named managers: a name, a model, a folder and extra starting instructions each.

The console alone writes tools/console/.state/named-managers.json in the main checkout; the
daemon reads it at every open and launch. A missing file means none. Unlike the model settings,
one malformed value makes the whole file unreadable: an agent must never start without the
instructions its owner gave it because part of the file was damaged.
"""

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# The same retry as the model settings (models/choices.py says why the private name is used).
from claude_sessions.models.model_ceiling import _read_bytes, main_checkout

SETUPS_PARTS = ("tools", "console", ".state", "named-managers.json")
_MAIN = main_checkout(Path(__file__).resolve())
SETUPS_FILE = _MAIN.joinpath(*SETUPS_PARTS) if _MAIN else None
VERSION = 1
# The limits of the console's signal_console/named_managers/fields.py: a file past them wasn't
# written by it. Both must call the same files damaged, or its Restore couldn't repair one.
MAX_SETUPS = 20
MAX_NAME_CHARS = 60
MAX_REPO_CHARS = 1000
MAX_INSTRUCTIONS_CHARS = 8000
_ID = re.compile(r"[0-9a-f]{8}")
_KEYS = frozenset({"id", "name", "model", "repo", "instructions"})


class SetupsUnreadable(ValueError):
    """The file is there but can't be read, or something in it is malformed."""


@dataclass(frozen=True)
class NamedSetup:
    """One named manager as the owner set it up.

    Attributes:
        id: 8 hex characters; it stays when the owner renames it.
        name: What the owner calls it.
        model: The model it starts on, or None for the usual one for managers.
        repo: The folder it works in, or None for Signal's own.
        instructions: What the owner adds to its role prompt; may be empty.
    """

    id: str
    name: str
    model: str | None
    repo: str | None
    instructions: str


def load_setups(path: Path | None = None) -> tuple[NamedSetup, ...]:
    """Read every named manager, in the file's order; () when there is no file.

    Raises:
        SetupsUnreadable: See the module doc.
    """
    path = path or SETUPS_FILE  # Looked up per call, so tests can point it at a tmp file.
    if path is None:
        return ()
    try:
        data = json.loads(_read_bytes(path))
    except FileNotFoundError:
        return ()
    except (OSError, ValueError, RecursionError) as error:
        raise SetupsUnreadable(f"{path.name}: {error}") from error
    if not isinstance(data, dict) or set(data) != {"version", "managers"}:
        raise SetupsUnreadable(f"{path.name}: not a version and managers")
    if type(data["version"]) is not int or data["version"] != VERSION:
        raise SetupsUnreadable(f"{path.name}: not a version {VERSION} file")
    entries = data["managers"]
    if not isinstance(entries, list) or len(entries) > MAX_SETUPS:
        raise SetupsUnreadable(f"{path.name}: no usable list of managers")
    setups = tuple(_setup(entry) for entry in entries)
    is_unique = len({s.id for s in setups}) == len({_key(s.name) for s in setups}) == len(setups)
    if not is_unique:
        raise SetupsUnreadable(f"{path.name}: an id or a name is there twice")
    return setups


def find_by_name(name: str) -> NamedSetup | None:
    """The setup with this name (spaces around it and upper case don't matter), or None.

    Raises:
        SetupsUnreadable: See load_setups.
    """
    return next((setup for setup in load_setups() if _key(setup.name) == _key(name)), None)


def find_by_id(setup_id: str) -> NamedSetup | None:
    """The setup with this id, or None when the owner deleted it.

    Raises:
        SetupsUnreadable: See load_setups.
    """
    return next((setup for setup in load_setups() if setup.id == setup_id), None)


def _key(name: str) -> str:
    return name.strip().casefold()


def _setup(entry: Any) -> NamedSetup:
    """One checked entry of the file."""
    if not isinstance(entry, dict) or set(entry) != _KEYS:
        raise SetupsUnreadable("a named manager has missing or unknown fields")
    is_good = (
        isinstance(entry["id"], str)
        and _ID.fullmatch(entry["id"])
        and _is_name(entry["name"])
        # Only the type: opening refuses a model that can't be used, for that manager alone.
        and (entry["model"] is None or isinstance(entry["model"], str))
        and (entry["repo"] is None or _is_line(entry["repo"], MAX_REPO_CHARS))
        and _is_instructions(entry["instructions"])
    )
    if not is_good:
        raise SetupsUnreadable("a named manager has a value that can't be used")
    return NamedSetup(**entry)


def _is_line(value: Any, max_chars: int) -> bool:
    is_text = isinstance(value, str) and bool(value.strip())
    return is_text and value.isprintable() and len(value) <= max_chars


def _is_name(value: Any) -> bool:
    return _is_line(value, MAX_NAME_CHARS) and value == value.strip()


def _is_instructions(value: Any) -> bool:
    if not isinstance(value, str) or len(value) > MAX_INSTRUCTIONS_CHARS:
        return False
    # A NUL ends a process argument early, and a lone surrogate can't be written as UTF-8.
    return "\x00" not in value and not any("\ud800" <= char <= "\udfff" for char in value)
