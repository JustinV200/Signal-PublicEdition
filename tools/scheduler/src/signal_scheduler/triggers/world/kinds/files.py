"""The file trigger: a file (or folder) appears or changes.

  {"kind": "file", "path": "~/Downloads/report.pdf", "every_minutes": 10}

Only paths under the user's home or the repo may be watched. The path is resolved
(following every symlink) and the result must still be under one of those roots, so a
link can't point the watch elsewhere; it's checked at save and again on every check, in
case a link changed since. Device and system paths are refused: UNC and `\\\\.\\` or
`\\\\?\\` paths, Windows device names (NUL, CON, COM1...) and alternate data streams.
Only the file's size and modified time are read, never its contents, so a watch can't
carry a file's text anywhere. Appearing or changing fires; going away only updates the
memory. The first check is a baseline.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

from signal_scheduler.checks import CheckContext, Errors
from signal_scheduler.paths import REPO_ROOT
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import WorldError, check_spec, track_state
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"path"}
MAX_PATH_CHARS = 1000
DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$"} | {
    f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "0123456789¹²³"
}


def default_roots() -> tuple[Path, ...]:
    """The folders a file trigger may watch: the user's home and the repo."""
    return (Path.home(), REPO_ROOT)


def watch_path(raw: object, roots: tuple[Path, ...]) -> Path:
    """The resolved path a file trigger may watch.

    Raises:
        WorldError: Not a full path, a device or system path, or outside every root
            once symlinks are followed.
    """
    if not isinstance(raw, str) or not raw.strip() or len(raw) > MAX_PATH_CHARS:
        raise WorldError(f"Give a full path of up to {MAX_PATH_CHARS} characters.")
    # Two leading separators in any slash mix: a UNC, `\\?\` or `\\.\` path.
    if "\x00" in raw or raw.replace("/", "\\").startswith("\\\\"):
        raise WorldError("Network and device paths can't be watched.")
    path = Path(os.path.expanduser(raw))
    if not path.is_absolute() or path.drive.startswith(("\\\\", "//")):
        raise WorldError("Give a full path, such as ~/Downloads/report.pdf.")
    # Lexical check first: resolve() touches the disk (a UNC path would reach its host).
    if not any(_is_under(Path(os.path.normpath(path)), root) for root in roots):
        raise WorldError("Only paths under your home folder or the Signal repo can be watched.")
    # Before resolve() too: resolving a device name (~/NUL) can touch the device.
    if _is_device_path(path):
        raise WorldError("Device and system paths can't be watched.")
    try:
        resolved = path.resolve(strict=False)
    except (OSError, RuntimeError) as error:
        raise WorldError(f"Can't follow that path: {error}") from error
    if _is_device_path(resolved):
        raise WorldError("Device and system paths can't be watched.")
    if not any(_is_under(resolved, root) for root in roots):
        raise WorldError("Only paths under your home folder or the Signal repo can be watched.")
    return resolved


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a file trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    try:
        watch_path(spec.get("path"), default_roots())
    except WorldError as error:
        errors["path"] = str(error)
    return errors


def describe(spec: dict) -> str:
    """'The file "~/x.txt" appears or changes'."""
    return f"The file {json.dumps(spec['path'])} appears or changes"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check the file's size and modified time.

    Raises:
        WorldError: The path is no longer allowed (a link moved) or can't be read.
    """
    path = watch_path(spec["path"], sources.roots or default_roots())
    try:
        info = path.stat()
    except FileNotFoundError:
        info = None
    except OSError as error:
        raise WorldError(f"Can't check {path.name}: {error.strerror}") from error
    stamp = None if info is None else [info.st_size, info.st_mtime_ns]
    was_there = memory is not None and memory.get("state") is not None
    has_changed, memory = track_state(stamp, memory)
    if not has_changed or info is None:
        return memory, None
    change = "changed" if was_there else "appeared"
    modified = datetime.fromtimestamp(info.st_mtime, UTC).isoformat(timespec="seconds")
    data = {
        "source": "file",
        "path": str(path),
        "change": change,
        "size": info.st_size,
        "modified": modified,
    }
    return memory, make_event(f"A watched file {change}:", path.name, data)


def _is_device_path(path: Path) -> bool:
    """A Windows device name or data stream in any part, or a POSIX system folder."""
    for part in path.parts[1:]:
        if ":" in part:
            return True  # an alternate data stream ("file.txt:hidden")
        if part.split(".")[0].rstrip(" ").upper() in DEVICE_NAMES:
            return True
    return str(path).startswith(("\\\\.\\", "\\\\?\\", "/dev/", "/proc/", "/sys/"))


def _is_under(path: Path, root: Path) -> bool:
    try:
        return path.is_relative_to(root) or path.is_relative_to(root.resolve())
    except OSError:
        return False


KIND = TriggerKind(
    name="file",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
