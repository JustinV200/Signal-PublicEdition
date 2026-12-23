"""Build and parse the fields of a `file_version` item.

Part of files/. Peer fields are untrusted: anything that fails a check is refused whole with
FileVersionError. The builders run the same checks, so we never sign what peers would refuse.
A delete is a tombstone (`sha256` null); a rename is a tombstone plus a new path.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from signal_rooms.checks import (
    CheckError,
    bool_field,
    check_object,
    hex_field,
    int_field,
    list_field,
    nullable,
    one_of,
    text_field,
)
from signal_rooms.files.room_paths import (
    MAX_PATH_CHARS,
    FilePathError,
    check_rel_path,
    path_key,
)
from signal_rooms.signing import SignedRecord

FILE_VERSION = "file_version"
MAX_BASES = 8
MAX_AGENT_CHARS = 80

_REQUIRED = {
    "path": text_field(MAX_PATH_CHARS),
    "sha256": nullable(hex_field()),
    "size": int_field(0),
    "exec": bool_field(),
    "base": list_field(hex_field(), MAX_BASES, unique=True),
    "by": one_of("member", "agent"),
}
_OPTIONAL = {"agent": text_field(MAX_AGENT_CHARS)}


class FileVersionError(ValueError):
    """File version fields that are malformed or unsafe."""


@dataclass(frozen=True)
class FileVersion:
    """One accepted version of a path. `base` holds item hashes of the versions it replaces."""

    item: str
    author: str
    ts: int
    path: str
    key: str
    sha256: str | None
    size: int
    exec: bool
    base: tuple[str, ...]
    by: str
    agent: str | None

    @property
    def deleted(self) -> bool:
        """True for a tombstone."""
        return self.sha256 is None


def _validate(fields: object) -> dict:
    """Check the fields (schema, path rules, cross rules) and return them.

    Raises:
        FileVersionError: the first problem, in words.
    """
    try:
        checked = check_object(fields, _REQUIRED, _OPTIONAL, what="file_version")
        check_rel_path(checked["path"])
    except (CheckError, FilePathError) as error:
        raise FileVersionError(str(error)) from error
    if checked["sha256"] is None and (checked["size"] != 0 or checked["exec"]):
        raise FileVersionError("file_version: a delete has size 0 and no exec bit")
    if (checked["by"] == "agent") != ("agent" in checked):
        raise FileVersionError("file_version: agent goes with by 'agent' only")
    return checked


def version_fields(
    path: str, content: tuple[str | None, int, bool], base: Sequence[str], agent: str | None = None
) -> dict:
    """The item fields for a new version; `content` is (sha256, size, exec bit).

    Raises:
        FileVersionError: any field is malformed (same rules as parsing).
    """
    sha256, size, exec_bit = content
    fields = {
        "path": path,
        "sha256": sha256,
        "size": size,
        "exec": exec_bit,
        "base": list(base),
        "by": "member" if agent is None else "agent",
    }
    if agent is not None:
        fields["agent"] = agent
    return _validate(fields)


def tombstone_fields(path: str, base: Sequence[str]) -> dict:
    """The item fields deleting `path` (replacing the versions in `base`)."""
    return version_fields(path, (None, 0, False), base)


def parse_version(record: SignedRecord, fields: Mapping) -> FileVersion:
    """Parse an accepted item into a FileVersion.

    Raises:
        FileVersionError: it isn't a file_version item or its fields are refused.
    """
    if record.body.get("type") != FILE_VERSION:
        raise FileVersionError("not a file_version item")
    checked = _validate(dict(fields))
    return FileVersion(
        record.hash,
        record.author,
        record.body["ts"],
        checked["path"],
        path_key(checked["path"]),
        checked["sha256"],
        checked["size"],
        checked["exec"],
        tuple(checked["base"]),
        checked["by"],
        checked.get("agent"),
    )
