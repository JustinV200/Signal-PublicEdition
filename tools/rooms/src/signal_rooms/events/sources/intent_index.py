"""IntentIndex: which of our intents overlap another member's, worked out once per pair.

Part of events/sources. What it guarantees about cost is in README.md ("Overlap checking").
"""

import logging
from collections.abc import Callable, Iterable
from typing import NamedTuple

from signal_rooms.code.intents import (
    IndexedPaths,
    Intent,
    IntentEnd,
    IntentError,
    IntentRecord,
    OverlapWarning,
    index_paths,
    live_starts,
    parse_intent,
    shared_paths,
)

log = logging.getLogger(__name__)

MAX_INTENTS_PER_AUTHOR = 20  # the newest active ones of each member are compared
PATH_CHARS_PER_PASS = 25_600  # per member; as much as one intent of 64 paths of 400 characters

Activity = Callable[[str, str], int | None]


class _Ready(NamedTuple):
    """An intent whose paths are parsed and indexed."""

    intent: Intent
    paths: IndexedPaths


def _parse(record: IntentRecord) -> Intent | IntentEnd | None:
    """The record parsed, or None (logged) when it is refused."""
    try:
        return parse_intent(record)
    except IntentError as error:
        log.warning("events: skipping intent item %s: %s", record.hash, error)
        return None


def _head(record: IntentRecord) -> Intent | IntentEnd | None:
    """The record without its paths, whose cost the member chooses (`paths` is a stand-in)."""
    if record.fields.get("intent") == "start":
        record = IntentRecord(
            record.author, record.hash, record.ts, {**record.fields, "paths": ["x"]}
        )
    return _parse(record)


def _path_chars(record: IntentRecord) -> int:
    """How much text there is to parse in the record's paths, readable or not."""
    paths = record.fields.get("paths")
    return sum(len(p) for p in paths if isinstance(p, str)) if isinstance(paths, list) else 0


def _place(intent: Intent) -> tuple[str, str]:
    return intent.repo, intent.branch


class IntentIndex:
    """One room's intents, kept between passes."""

    def __init__(self) -> None:
        self.behind = False  # the last pass left intents for the next one
        self._heads: dict[str, Intent | IntentEnd | None] = {}  # None: refused
        self._ready: dict[str, _Ready | None] = {}
        self._shared: dict[tuple[str, str], tuple[str, ...]] = {}  # (ours, theirs) -> paths

    def overlaps(
        self, records: Iterable[IntentRecord], own_key: str, now: int, last_activity: Activity
    ) -> list[OverlapWarning]:
        """Every overlap between our newest active intents and another member's, as far as read.

        `records` are all the room's accepted intent items.
        """
        by_hash = {record.hash: record for record in records}
        self._heads = {
            item: self._heads[item] if item in self._heads else _head(record)
            for item, record in by_hash.items()
        }
        ours, others = self._newest_active(own_key, now, last_activity)
        self._read_paths([by_hash[head.hash] for head in (*ours, *others)])
        return self._compare(ours, others)

    def _newest_active(
        self, own_key: str, now: int, last_activity: Activity
    ) -> tuple[list[Intent], list[Intent]]:
        """Our newest active starts, and the others' on the same repos and branches, each newest
        first. Whether an old start is still active can take a git call, so it is asked last."""
        heads = [head for head in self._heads.values() if head is not None]
        mine = [head for head in heads if head.author == own_key]
        ours = live_starts(mine, now, last_activity)[-MAX_INTENTS_PER_AUTHOR:]
        places = {_place(intent) for intent in ours}
        near = [
            head
            for head in heads
            if head.author != own_key and (isinstance(head, IntentEnd) or _place(head) in places)
        ]
        by_author: dict[str, list[Intent]] = {}
        for intent in live_starts(near, now, last_activity) if ours else ():
            by_author.setdefault(intent.author, []).append(intent)
        others = [i for own in by_author.values() for i in own[: -MAX_INTENTS_PER_AUTHOR - 1 : -1]]
        return ours[::-1], others

    def _read_paths(self, records: list[IntentRecord]) -> None:
        """Parse the paths not read yet, within each member's budget; forget all other paths."""
        ready = {r.hash: self._ready[r.hash] for r in records if r.hash in self._ready}
        spent: dict[str, int] = {}
        self.behind = False
        for record in records:
            if record.hash in ready:
                continue
            total = spent.get(record.author, 0) + _path_chars(record)
            if record.author in spent and total > PATH_CHARS_PER_PASS:
                self.behind = True
                continue
            spent[record.author] = total
            intent = _parse(record)
            usable = isinstance(intent, Intent)
            ready[record.hash] = _Ready(intent, index_paths(intent.paths)) if usable else None
        self._ready = ready

    def _compare(self, ours: list[Intent], others: list[Intent]) -> list[OverlapWarning]:
        """The overlapping pairs, comparing only those without an answer."""
        answers: dict[tuple[str, str], tuple[str, ...]] = {}
        found = []
        for mine in filter(None, (self._ready.get(head.hash) for head in ours)):
            for theirs in filter(None, (self._ready.get(head.hash) for head in others)):
                if _place(mine.intent) != _place(theirs.intent):
                    continue
                pair = (mine.intent.hash, theirs.intent.hash)
                shared = self._shared.get(pair)
                if shared is None:
                    shared = shared_paths(mine.paths, theirs.paths)
                answers[pair] = shared
                if shared:
                    found.append(OverlapWarning(mine.intent, theirs.intent, shared))
        self._shared = answers
        return found
