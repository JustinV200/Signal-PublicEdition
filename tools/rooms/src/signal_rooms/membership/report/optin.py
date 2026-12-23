"""What the user ticked to share with one room, and the content behind each tick.

Part of membership/report. Kept in the room's state folder as report_optin.json. Content that
isn't ticked stays in that file and never leaves the PC: `OptIn.shared()` is the only way opt-in
data enters a report. Nothing is scanned; a file is its base name and size. The file names the
membership it was saved under (`sharing.membership_of`) and is deleted when read under another.
"""

import json
import logging
import stat
from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from signal_rooms.checks import list_field, one_of
from signal_rooms.membership.report.errors import ReportError
from signal_rooms.membership.report.schema import FILE_ENTRY, MAX_ENTRIES, OPT_IN_FIELDS
from signal_rooms.owner_only import read_text, remove_file, write_json_atomic
from signal_rooms.paths import room_state_dir

log = logging.getLogger(__name__)
FILE_NAME = "report_optin.json"
UNREADABLE = "Can't read your saved choices for this room right now. Try again in a moment."
UNREADABLE_ON_SAVE = (
    "Can't read your saved choices for this room right now, so nothing was changed. "
    "Try again in a moment."
)
_TICKS = list_field(one_of(*OPT_IN_FIELDS), len(OPT_IN_FIELDS), unique=True)


@dataclass(frozen=True)
class OptIn:
    """One room's ticks and content. The default shares nothing."""

    ticked: frozenset[str] = frozenset()  # of "files", "information", "scripts"
    files: tuple[dict, ...] = ()
    information: str | None = None
    scripts: tuple[dict, ...] = ()

    def shared(self) -> dict[str, Any]:
        """The report's `opt_in`: only parts that are ticked and non-empty."""
        content = self.to_json()
        return {
            name: content[name] for name in OPT_IN_FIELDS if name in self.ticked and content[name]
        }

    def to_json(self) -> dict[str, Any]:
        """Everything, ticked or not (the file's shape and the user's own view)."""
        return {
            "ticked": sorted(self.ticked),
            "files": list(self.files),
            "information": self.information,
            "scripts": list(self.scripts),
        }


def updated(current: OptIn, change: Mapping[str, Any]) -> OptIn:
    """`current` with only the keys in `change` replaced (`files` arrives as a list of paths).

    Raises:
        ReportError: a value is refused, in words.
    """
    new = current
    if "ticked" in change:
        _require("ticked", _TICKS(change["ticked"]))
        new = replace(new, ticked=frozenset(change["ticked"]))
    if "files" in change:
        paths = change["files"]
        if not isinstance(paths, list) or len(paths) > MAX_ENTRIES:
            raise ReportError(f"Pick at most {MAX_ENTRIES} files.")
        new = replace(new, files=tuple(file_entry(path) for path in paths))
    if "information" in change:
        new = replace(new, information=_information(change["information"]))
    if "scripts" in change:
        _require("scripts", OPT_IN_FIELDS["scripts"](change["scripts"]))
        new = replace(new, scripts=tuple(change["scripts"]))
    return new


def file_entry(path: str) -> dict[str, Any]:
    """`{"name", "size"}` of one picked file; its path and contents are not kept.

    Raises:
        ReportError: not a regular file, or its name can't be shown.
    """
    if not isinstance(path, str) or not path:
        raise ReportError("A file has to be given as a path.")
    name = Path(path).name
    try:
        found = Path(path).stat()
    except (OSError, ValueError) as error:
        raise ReportError(f"Can't read the file {name!r}.") from error
    if not stat.S_ISREG(found.st_mode):
        raise ReportError(f"{name!r} isn't a file.")
    entry = {"name": name, "size": found.st_size}
    _require(f"file {name!r}", FILE_ENTRY(entry))
    return entry


def load_opt_in(state_dir: Path, room_id: str, membership: str) -> OptIn:
    """The room's opt-in; nothing ticked when the file is missing, damaged or of another
    membership. That last one is deleted: a re-ordered log could make its membership current
    again. So hold the lock that saves take.

    Raises:
        ReportError: the file is there but can't be read (a save mustn't replace it then).
    """
    path = room_state_dir(state_dir, room_id) / FILE_NAME
    try:
        if not path.exists():  # read_text would wait a while for a file that isn't there
            return OptIn()
        data = json.loads(read_text(path))
        if data["membership"] != membership:
            remove_file(path)
            return OptIn()
        _require("ticked", _TICKS(data["ticked"]))
        for name, check in OPT_IN_FIELDS.items():
            if data[name] not in (None, []):
                _require(name, check(data[name]))
        return OptIn(
            frozenset(data["ticked"]),
            tuple(data["files"]),
            data["information"],
            tuple(data["scripts"]),
        )
    except FileNotFoundError:
        return OptIn()
    except OSError as error:
        raise ReportError(UNREADABLE) from error
    except (ValueError, KeyError, TypeError) as error:
        log.warning("report: ignoring a damaged %s: %s", FILE_NAME, type(error).__name__)
        return OptIn()


def save_opt_in(state_dir: Path, room_id: str, opt_in: OptIn, membership: str) -> None:
    """Write the room's opt-in for this membership (owner-only, atomic).

    Raises:
        OSError: it couldn't be written.
    """
    data = {**opt_in.to_json(), "membership": membership}
    write_json_atomic(room_state_dir(state_dir, room_id) / FILE_NAME, data)


def drop_opt_in(state_dir: Path, room_id: str) -> None:
    """Forget the room's ticks and content, so a rejoin starts with nothing ticked."""
    remove_file(room_state_dir(state_dir, room_id) / FILE_NAME)


def _information(value: Any) -> str | None:
    """Typed text with Windows line ends made plain; blank means none."""
    if value is None or (isinstance(value, str) and not value.strip()):
        return None
    if isinstance(value, str):
        value = value.replace("\r\n", "\n")
    _require("information", OPT_IN_FIELDS["information"](value))
    return value


def _require(what: str, problem: str | None) -> None:
    if problem:
        raise ReportError(f"{what}: {problem}")
