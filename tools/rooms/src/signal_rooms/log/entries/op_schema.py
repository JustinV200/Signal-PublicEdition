"""Shapes shared by every log op: the schema type, the entry header and the entry error."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field

from signal_rooms.checks import Check


class EntryError(ValueError):
    """A log entry body that doesn't fit its op's schema."""


@dataclass(frozen=True)
class OpSchema:
    """The fields one op carries, on top of the envelope.

    `rule` is a cross-field check on the whole body: it returns a problem in words, or None.
    """

    required: Mapping[str, Check]
    optional: Mapping[str, Check] = field(default_factory=dict)
    rule: Callable[[dict], str | None] | None = None


@dataclass(frozen=True)
class EntryHeader:
    """The envelope of an entry: room id (None for create), parent hash, author seq, unix time."""

    room: str | None
    parent: str | None
    seq: int
    ts: int
