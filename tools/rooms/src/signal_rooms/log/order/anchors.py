"""Which authors built on each entry: the data behind "anchored" in walk.py.

Computed once per walk and holder of the room (bans change between passes), bottom-up, so a walk
doesn't rescan a subtree for every candidate in every round.
"""

from typing import Any, NamedTuple

from signal_rooms.log.order.graph import LogGraph
from signal_rooms.log.order.muted import muted_entries
from signal_rooms.log.order.rule_api import Holder, Rules

ROTATE_OP = "rotate_owner_key"  # the one op the orderer knows: the Forks exception


class Anchors(NamedTuple):
    """Per entry: authors of its non-banned strict descendants, and of its rotate descendants."""

    authors: dict[str, frozenset[str]]
    rotate_authors: dict[str, frozenset[str]]


def descendant_authors(
    graph: LogGraph, banned: frozenset[str], rules: Rules[Any], holder: Holder
) -> Anchors:
    """Collect `Anchors` for every entry under the root.

    A banned entry, or a muted one (muted.py; it depends on `holder`, who owns the room now),
    doesn't count itself, but what was built on it still does.
    """
    if graph.root is None:
        return Anchors({}, {})
    layers = [graph.root]
    index = 0
    while index < len(layers):  # breadth-first list; reversed, children come before parents
        layers.extend(graph.children(layers[index]))
        index += 1
    muted = muted_entries(
        graph,
        [h for h in layers if h not in banned],
        holder[0],
        lambda h: rules.removes(graph.entry(h), holder),
        lambda h: rules.uses_code(graph.entry(h), holder),
    )
    authors: dict[str, frozenset[str]] = {}
    rotates: dict[str, frozenset[str]] = {}
    for entry_hash in reversed(layers):
        found: set[str] = set()
        found_rotates: set[str] = set()
        for child in graph.children(entry_hash):
            entry = graph.entry(child)
            if child not in banned and child not in muted:
                found.add(entry.author)
                if entry.op == ROTATE_OP:
                    found_rotates.add(entry.author)
            found |= authors[child]
            found_rotates |= rotates[child]
        # What a use of the owner's code names, its signer built on too. The use waits for it, so
        # an old-dated rival mustn't slip in between.
        found |= {
            graph.entry(use).author
            for use in graph.namers(entry_hash)
            if use not in banned and rules.uses_code(graph.entry(use), holder)
        }
        authors[entry_hash] = frozenset(found)
        rotates[entry_hash] = frozenset(found_rotates)
    return Anchors(authors, rotates)
