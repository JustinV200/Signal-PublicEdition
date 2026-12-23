"""The "abliterated" table of the model settings file, checked.

Every doubtful entry is left out, so nothing runs on it. A table or a `marked` list that
can't be read is `is_broken`: the marks would be lost, so the caller turns Local off.
"""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from claude_sessions.models.abliterated.names import is_abliterated
from claude_sessions.models.ref import ModelRefused, Source, parse_ref

logger = logging.getLogger(__name__)

SERVERS = ("lm_studio", "ollama", "llama_cpp")
FORMATS = ("gguf", "safetensors")
# What `write_roles` takes: two roles and a helper's four jobs. Never a room.
WRITE_ROLES = ("main", "manager", "building", "reviewing", "planning", "design")
SHA256 = re.compile(r"[0-9a-f]{64}")


@dataclass(frozen=True)
class PinnedFile:
    """One file as approved; `path` is relative to the server's models folder."""

    path: str
    size: int
    mtime_ns: int
    sha256: str


@dataclass(frozen=True)
class Pin:
    """What the owner approved for one model.

    Attributes:
        server: One of SERVERS.
        uploader: Who made it, as shown at approval.
        format: One of FORMATS.
        normal: The normal version's "local/<id>", or None.
        files: The main file first; empty for Ollama.
        digest: Ollama's digest, else "".
        pinned_on: The date, for the page.
    """

    server: str
    uploader: str
    format: str
    normal: str | None = None
    files: tuple[PinnedFile, ...] = ()
    digest: str = ""
    pinned_on: str = ""


@dataclass(frozen=True)
class AbliteratedSettings:
    """The table; the defaults mean nothing is pinned or allowed.

    Attributes:
        pins: By "local/<id>".
        variant: Normal model to the abliterated one new agents get instead.
        write_roles: Who may edit files and run commands (from WRITE_ROLES).
        rooms: Whether such a model may answer in a room, reading only.
        marked: Models the owner says are abliterated, whatever their names.
        is_broken: The table or `marked` couldn't be read.
    """

    pins: Mapping[str, Pin] = field(default_factory=dict)
    variant: Mapping[str, str] = field(default_factory=dict)
    write_roles: frozenset[str] = frozenset()
    rooms: bool = False
    marked: frozenset[str] = frozenset()
    is_broken: bool = False


def parse_abliterated(value: Any) -> AbliteratedSettings:
    """Read the table (None when the file has none); never raises."""
    if value is None:
        return AbliteratedSettings()
    marked = _marked(value.get("marked", [])) if isinstance(value, dict) else None
    if marked is None:
        logger.warning("model settings: the abliterated table isn't usable; Local is off")
        return AbliteratedSettings(is_broken=True)
    roles = value.get("write_roles")
    return AbliteratedSettings(
        pins=_pins(value.get("pins")),
        variant=_variant(value.get("variant"), marked),
        write_roles=frozenset(r for r in WRITE_ROLES if isinstance(roles, list) and r in roles),
        rooms=value.get("rooms") is True,
        marked=marked,
    )


def _local(value: Any) -> str | None:
    """value as a stored local model, or None when it isn't one."""
    if not isinstance(value, str):
        return None
    try:
        ref = parse_ref(value)
    except ModelRefused:
        return None
    return ref.stored if ref.source is Source.LOCAL else None


def _marked(value: Any) -> frozenset[str] | None:
    if not isinstance(value, list):
        return None
    refs = [_local(item) for item in value]
    return None if None in refs else frozenset(refs)


def _variant(value: Any, marked: frozenset[str]) -> dict[str, str]:
    found = {}
    for normal, other in value.items() if isinstance(value, dict) else ():
        key, target = _local(normal), _local(other)
        if key and target and is_abliterated(parse_ref(target), marked):
            found[key] = target
    return found


def _pins(value: Any) -> dict[str, Pin]:
    found = {}
    for name, entry in value.items() if isinstance(value, dict) else ():
        ref, pin = _local(name), _pin(entry)
        if ref and pin:
            found[ref] = pin
        else:
            logger.warning("model settings: a pin isn't usable and is left out")
    return found


def _pin(entry: Any) -> Pin | None:
    if not isinstance(entry, dict):
        return None
    server, uploader = entry.get("server"), entry.get("uploader")
    normal, digest = entry.get("normal"), entry.get("digest", "")
    if server not in SERVERS or entry.get("format") not in FORMATS:
        return None
    if not isinstance(uploader, str) or not uploader.strip() or not isinstance(digest, str):
        return None
    if normal is not None and _local(normal) is None:
        return None
    files = _files(entry.get("files", []))
    is_proven = bool(digest) if server == "ollama" else bool(files)
    if files is None or not is_proven:
        return None
    pinned_on = str(entry.get("pinned_on", ""))
    return Pin(server, uploader, entry["format"], _local(normal), files, digest, pinned_on)


def _files(value: Any) -> tuple[PinnedFile, ...] | None:
    """The files, or None when any of them is doubtful."""
    if not isinstance(value, list):
        return None
    files = []
    for item in value:
        if not isinstance(item, dict):
            return None
        path, size = item.get("path"), item.get("size")
        mtime, sha = item.get("mtime_ns"), item.get("sha256")
        if not isinstance(path, str) or not path or type(size) is not int or size <= 0:
            return None
        if type(mtime) is not int or not isinstance(sha, str) or not SHA256.fullmatch(sha):
            return None
        files.append(PinnedFile(path, size, mtime, sha))
    return tuple(files)
