"""Intent records and parsed forms: the plain data the intents package passes around.

Sits between the room log glue (which turns accepted `intent` items into IntentRecord) and the
pure logic in fields/active/overlap/render. No imports from the content package on purpose.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


class IntentError(ValueError):
    """An intent's fields are malformed or unsafe; the message says why, in words."""


@dataclass(frozen=True)
class IntentRecord:
    """One accepted intent item: its author (hex public key), item hash, ts and top-level fields."""

    author: str
    hash: str
    ts: int
    fields: Mapping[str, Any]


@dataclass(frozen=True)
class Intent:
    """A parsed start: who works on which paths of a repo branch. `paths` are display forms."""

    author: str
    hash: str
    ts: int
    repo: str
    branch: str
    paths: tuple[str, ...]
    task: str


@dataclass(frozen=True)
class IntentEnd:
    """A parsed end: `author` says the start item with hash `start` is over."""

    author: str
    hash: str
    ts: int
    start: str


@dataclass(frozen=True)
class OverlapWarning:
    """`new` and `other` (a different member) touch the same `shared` paths on one repo branch."""

    new: Intent
    other: Intent
    shared: tuple[str, ...]
