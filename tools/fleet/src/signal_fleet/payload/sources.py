"""Reading `backup sources --json`, the list of what this PC has (backup's version 1 contract)."""

import json
from dataclasses import dataclass

from signal_fleet.errors import Refused

VERSION = 1
# The part ids fleet knows what to do with; "git:<name>" and "extra:<n>" come on top.
KNOWN_IDS = ("signal", "claude", "claude-json", "rooms-folders", "vault", "signal-keys")
KNOWN_KINDS = ("tree", "file", "git")


@dataclass(frozen=True)
class SourcePart:
    """One thing on this PC. `exclude` holds absolute paths, `*` in place of one name."""

    id: str
    kind: str
    path: str
    exists: bool
    exclude: tuple[str, ...]
    secret: bool

    @property
    def is_known(self) -> bool:
        """False: a newer backup's part, which stays here and is named."""
        named = self.id in KNOWN_IDS or self.id.startswith(("git:", "extra:"))
        return named and self.kind in KNOWN_KINDS


@dataclass(frozen=True)
class Sources:
    """The whole document. `reenter` holds (tool, what) pairs."""

    platform: str
    pc_id: str
    parts: tuple[SourcePart, ...]
    reenter: tuple[tuple[str, str], ...]

    def part(self, part_id: str) -> SourcePart | None:
        """The part with this id, or None."""
        return next((part for part in self.parts if part.id == part_id), None)


def _field(record: dict, name: str, shape: type):
    value = record[name]
    if type(value) is not shape:
        raise TypeError(name)
    return value


def _part(record: dict) -> SourcePart:
    exclude = _field(record, "exclude", list)
    if not all(isinstance(path, str) for path in exclude):
        raise TypeError("exclude")
    return SourcePart(
        id=_field(record, "id", str),
        kind=_field(record, "kind", str),
        path=_field(record, "path", str),
        exists=_field(record, "exists", bool),
        exclude=tuple(exclude),
        secret=_field(record, "secret", bool),
    )


def read_sources(text: str) -> Sources:
    """The document `backup sources --json` printed. Unknown fields are ignored.

    Raises:
        Refused: any other shape, so that nothing is turned off for a list fleet can't read.
    """
    try:
        data = json.loads(text)
        if data["v"] != VERSION:
            raise ValueError("version")
        parts = tuple(_part(record) for record in _field(data, "parts", list))
        reenter = tuple(
            (_field(record, "tool", str), _field(record, "what", str))
            for record in _field(data, "reenter", list)
        )
        sources = Sources(_field(data, "platform", str), _field(data, "pc_id", str), parts, reenter)
    except (ValueError, KeyError, TypeError):
        raise Refused(
            "`backup sources` printed something fleet can't read; are fleet and backup on the "
            "same version?"
        ) from None
    if len({part.id for part in parts}) != len(parts) or sources.part("signal") is None:
        raise Refused("`backup sources` didn't list Signal's own folder once")
    return sources
