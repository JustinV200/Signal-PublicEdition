"""Which entries by an owner stop counting once their recovery code was used.

Part of log/recovery. A use of the code (a hand-over or a rotate) fixes what its owner's key had
signed: their entry counts only if it is under the use, after it, or named by it (`beside`: the
last entry of each other branch the signer had seen) or under one it names. So a former owner, or a
thief with their identity key, can't date an entry back to undo the use. Two uses side by side end
the room.
"""

from collections.abc import Iterable

from signal_rooms.log.order import LogGraph
from signal_rooms.log.recovery.spent import commits, standing_uses, under


def voided(
    graph: LogGraph, holders: Iterable[tuple[str, str]], trusted: str | None = None
) -> dict[str, frozenset[str]]:
    """Each use of a code -> the entries that don't count because of it. `holders`: each (owner,
    public key of their code) there was. `trusted`: a made-up signature a preview takes as good."""
    found: dict[str, frozenset[str]] = {}
    for owner, code in holders:
        uses = standing_uses(graph, code, trusted)
        if len(uses) != 1:
            continue  # none, or contested: then the room is over (RoomRules.settle)
        use = uses[0]
        counts = under(graph, [use, *graph.entries[use].body.get("beside", ())])
        if not any(commits(graph.entries[h].body, code) for h in counts):
            continue  # signed without the entry that made the code: refused (spent.py)
        counts |= graph.after(use)
        found[use] = found.get(use, frozenset()) | frozenset(
            h for h, e in graph.entries.items() if e.author in (owner, code) and h not in counts
        )
    return found
