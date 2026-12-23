"""Walks over the parent links inside one reply's log entries (for the entry gate).

Part of sync/rooms. `entries` maps hash -> verified record; a parent outside the reply ends a walk.
"""

from collections.abc import Iterable, Mapping

from signal_rooms.log import VerifiedRecord
from signal_rooms.log.entries.links import links_of


def ancestors(entries: Mapping[str, VerifiedRecord], starts: Iterable[str]) -> set[str]:
    """`starts` that are in the reply, plus their ancestors within the reply."""
    seen: set[str] = set()
    todo = list(starts)
    while todo:
        if (current := todo.pop()) in entries and current not in seen:
            seen.add(current)
            todo += links_of(entries[current].body)
    return seen


def with_descendants(
    entries: Mapping[str, VerifiedRecord], order: list[str], roots: set[str]
) -> set[str]:
    """`roots` plus every reply entry built on one of them (`order` is parent first)."""
    found = set(roots)
    for entry_hash in order:
        if entries[entry_hash].body["parent"] in found:
            found.add(entry_hash)
    return found
