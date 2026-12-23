"""The spent-code rule: a recovery code that was already used can't be used to take a room.

Part of log/recovery. The hole: a thief who finds a spent code K0 (the honest owner rotated with
it at parent P1) signs another rotate with K0 at a parent placed BEFORE the honest one. At that
place K0 is still current, so no place-local rule can refuse it, and the honest rotate then
fails its key check. No graph rule can tell which of two uses of one code is the honest one
(votes, kicks and fork positions can all be staged by whoever holds the code), so the rule
doesn't try: two contested uses end the room (contested.py).

A use of K is a `rotate_owner_key` authored by K, or a transfer / step-down / leave whose
`recovery_sig` is by K and verifies. The rule reads the whole graph (pure: the graph is a
function of the entry set), settles all uses of one code once, and each check is a lookup:
1. A use whose branch never reaches the root (an orphan) is ignored.
2. A use is ignored only for a reason that sits in the entry itself, because the real rules
   would certainly refuse it whatever the room looks like: a rotate whose next recovery key is
   K, its own author or its new key. Everything else counts, even a use the rules will drop
   (erring toward "counts" can only end a room, and only a code holder can trigger that).
   So an honest mistaken use, such as a transfer to a non-member, spends the code and the
   members start a new room.
3. A counted use below another counted use came after the code was spent: refused.
4. If more than one counted use remains, every one of them is refused and the room ends. A single
   remaining use is judged by the normal rules.

So a holder of a spent code can never take the room, only end it; the members then start a new
room (same as the lost-owner-key limit). A stolen owner key alone, with the code safe, is
unaffected. An honest use the rules drop still spends the code for retries placed below it.
"""

import weakref
from collections.abc import Iterable, Mapping
from typing import Any

from signal_rooms.log.recovery.signature import sig_verifies
from signal_rooms.log.recovery.walks import EntryLike, GraphView, nested_uses
from signal_rooms.log.rules import EntryView, RoomState

ROTATE = "rotate_owner_key"
_HAND_OVER_OPS = frozenset({"transfer", "step_down", "leave"})
_BLIND = "signed without the entry that made this recovery code"
_CONTESTED = "this recovery code was used more than once, so none of its uses can stand"

# graph -> recovery key -> {use hash: problem}. Graphs never change once built.
_VERDICTS: weakref.WeakKeyDictionary[Any, dict[str, dict[str, str]]] = weakref.WeakKeyDictionary()


def recovery_signer(entry: EntryView) -> str | None:
    """The recovery key an entry claims to use: a rotate's author, a hand-over's signer."""
    op = entry.body["op"]
    if op == ROTATE:
        return entry.author
    if op in _HAND_OVER_OPS:
        return (entry.body.get("recovery_sig") or {}).get("public_key")
    return None


def uses_of(graph: GraphView, key: str, trusted: str | None = None) -> list[str]:
    """Hashes of every entry in `graph` that uses recovery key `key` (forged sigs don't count)."""
    return sorted(
        h
        for h, e in graph.entries.items()
        if recovery_signer(e) == key
        and (
            e.body["op"] == ROTATE
            or e.body["recovery_sig"]["sig"] == trusted
            or sig_verifies(e, key)
        )
    )


def _is_counted(entry: EntryLike, key: str) -> bool:
    """False only if the entry itself shows the rules would refuse it (rule 2)."""
    body = entry.body
    if body["op"] != ROTATE:
        return True
    return body["recovery_key"]["public_key"] not in {key, entry.author, body["new_key"]}


def standing_uses(graph: GraphView, key: str, trusted: str | None = None) -> list[str]:
    """The counted uses of `key` that don't sit on another one (more than one: contested)."""
    uses = [u for u in uses_of(graph, key, trusted) if _is_counted(graph.entries[u], key)]
    return [u for u, above in nested_uses(graph, uses).items() if not above]


def under(graph: GraphView, starts: Iterable[str]) -> set[str]:
    """`starts` and all their ancestors (the held ones)."""
    seen: set[str] = set()
    for start in starts:
        current: str | None = start
        while current in graph.entries and current not in seen:
            seen.add(current)
            current = graph.entries[current].body.get("parent")
    return seen


def commits(body: Mapping[str, Any], code: str) -> bool:
    """Whether an entry makes `code` the room's recovery key."""
    return (body.get("recovery_key") or {}).get("public_key") == code


def _knows_code(graph: GraphView, use: str, key: str) -> bool:
    """Whether `use` sits on, or names, the entry that made its code (or what sits on that)."""
    known = under(graph, [use, *graph.entries[use].body.get("beside", ())])
    return any(commits(graph.entries[h].body, key) for h in known)


def _judge(graph: GraphView, key: str) -> dict[str, str]:
    """Settle every use of `key` once: use hash -> why it can't stand (absent means it may)."""
    uses = [u for u in uses_of(graph, key) if _is_counted(graph.entries[u], key)]
    blind = {u: _BLIND for u in uses if not _knows_code(graph, u, key)}
    if len(uses) < 2:
        return blind
    above = nested_uses(graph, uses)
    problems = blind | {u: f"already spent by {a}" for u, a in above.items() if a}
    firsts = [u for u, a in above.items() if not a]
    if len(firsts) > 1:
        problems |= dict.fromkeys(firsts, _CONTESTED)
    return problems


def spent_problem(state: RoomState, entry: EntryView) -> str | None:
    """Why `entry` can't use its recovery code because the code was used more than once.

    Fails closed when the entry has no graph (a bare entry can't see the other uses).
    """
    key = recovery_signer(entry)
    if key is None:
        return None
    graph = getattr(entry, "graph", None)
    if graph is None:
        return "recovery checks need the whole log"
    per_key = _VERDICTS.setdefault(graph, {})
    if key not in per_key:
        per_key[key] = _judge(graph, key)
    return per_key[key].get(entry.hash)
