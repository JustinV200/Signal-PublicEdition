"""Judge a reply's structurally sound log entries by a trial replay (step 2 of the entry gate).

Part of sync/rooms. The room's real order and rules (ROOM_RULES, recovery included) run in memory
over the held entries plus the reply's; nothing is written. The trial only tells us which keys
are ANCHORED: owner, manager or member in any trial state (kicked and departed keys included)
and the recovery keys committed in entries the trial places (held or in the reply; a commit
the rules refuse anchors nothing, or a departed key could mint anchored keys without end).

Kept (with their reply ancestors, so nothing stored is an orphan): every entry by an anchored
key, placed or not. Replay, not the gate, decides validity: unplaced entries still steer the
order (a fork's descendants anchor it, spec 7.7 "Forks"), items name them as log heads and the
spent-code rule counts dropped uses, so a replica that dropped them could diverge for good.
Replicas that end up holding the same entries replay to the same room.

A never-seen key's join is kept if an anchored key's reply entry builds on it, or if the trial
places it on a held or kept entry (8 such unvouched joins per reply). Its other unkept entries
are skipped without an offense if a held or reply join is by it, a rotate names it as `new_key`
or any entry commits it as a recovery key (another replica may have admitted it: an override
racing a kick, a contested rotate), if they sit under a departed key's entry dropped for its
cap, or if the reply was cut (the entry they sit under may come later); they are bad otherwise.

Known limit: a key that isn't a member now (kicked, left, rotated out) keeps at most
MAX_DEPARTED_ENTRIES held entries that are unplaced or joins, counting the never-seen keys'
entries it carried in under them; past that they are skipped, unless a placed entry other than
a join builds on them (a join places on a live code whoever signs it, so it vouches for
nothing). Its placed history otherwise never counts. Honest use never gets near it, but a
departed key that floods forks past it may leave replicas apart.
Accepted limit (a): when a spent-code freeze unplaces an honest rotate X, a later rotate Y by
the key X committed is anchored by nothing. A replica that held Y before the thief's rotate
arrived keeps it; a fresh replica skips it. Y can't change state either way (X never places,
so its key is never the recovery key).
Joins: the log rules need a pass signed by the code's or invite's own daemon (join_pass.py), so
a join can't be dated onto a dead code, and one unbound to a code or invite it builds on never
reaches here (join_binding.py; a join naming an entry it doesn't build on stays with the trial).
Anyone holding a live code can still mint keys that pass, so the cap stays.
"""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import NamedTuple

from signal_rooms.log import LogStore, VerifiedRecord
from signal_rooms.log.order import ReplayResult, replay
from signal_rooms.log.recovery import ROOM_RULES
from signal_rooms.log.rules import RoomState
from signal_rooms.sync.rooms.reply_tree import ancestors, with_descendants

JOIN_OPS = frozenset({"join_request", "invite_accept", "dm_join"})
MAX_NEW_JOINS = 8  # placed joins per reply by never-seen keys nothing builds on; more are skipped
ROTATE_OP = "rotate_owner_key"
MAX_DEPARTED_ENTRIES = 4096  # held entries per key that isn't a member now; more are skipped


@dataclass(frozen=True)
class GateRoom:
    """What the gate reads of the room: its id and log."""

    room_id: str
    log: LogStore


class _Keys(NamedTuple):
    """The anchored keys, the members in the trial's final state and every placed hash."""

    anchored: set[str]
    members: set[str]
    placed: frozenset[str]


class Judged(NamedTuple):
    """Hashes to keep (parent first), hashes skipped without offense, and the bad count."""

    kept: list[str]
    skipped: frozenset[str]
    bad: int


def judge_by_trial(
    entries: dict[str, VerifiedRecord], order: list[str], room: GateRoom, cut: bool = False
) -> Judged:
    """Judge the reply entries `order` (parent first) by trial replay; see the module header.

    `cut`: the reply was cut short, so junk in it may sit under an entry it didn't reach.
    """
    held = [r for h in room.log.hashes() if (r := room.log.get(h)) is not None]
    reply = [entries[h] for h in order]
    result = replay(held + reply, ROOM_RULES)
    placed = set(order) & set(result.states)
    anchored = _anchored_keys(result, [r for r in held + reply if r.hash in result.states])
    members = set(result.state.members) if result.state else set()
    keys = _Keys(anchored, members, frozenset(result.states))
    roots = {h for h in order if entries[h].author in anchored}
    # Never cap what a placed entry builds on (dropping it would drop that entry too), except a
    # join: anyone can place one on a live code, so it vouches for nothing and is capped itself.
    real = {h for h in placed if entries[h].body["op"] not in JOIN_OPS}
    over = _over_cap(entries, order, roots - ancestors(entries, real), held, keys)
    roots -= with_descendants(entries, order, over)
    keep = ancestors(entries, roots) & set(order)  # the walk may pass reply entries we hold
    joins = [h for h in order if entries[h].body["op"] in JOIN_OPS and h not in keep]
    strangers = [h for h in joins if h in placed and entries[h].author not in anchored]
    keep |= _stranger_joins(entries, order, strangers, keep)
    excused = anchored | _tied_keys(held + reply)  # may be members on another replica
    # A forwarder can't help junk under a departed key's entry past its cap, or a cut reply.
    unblamed = set(order) if cut else ancestors(entries, over)
    skipped = {
        h for h in order if h not in keep and (entries[h].author in excused or h in unblamed)
    }
    bad = len(order) - len(keep) - len(skipped)  # never-seen keys' other entries
    return Judged([h for h in order if h in keep], frozenset(skipped), bad)


def _anchored_keys(
    result: ReplayResult[RoomState], committers: Iterable[VerifiedRecord]
) -> set[str]:
    """Keys that held a role in any trial state, plus recovery keys `committers` commit."""
    keys: set[str] = set()
    seen: set[int] = set()
    for state in result.states.values():
        if id(state.members) not in seen:  # states share unchanged mappings; skip repeats
            seen.add(id(state.members))
            keys |= state.members.keys()
        keys |= state.managers.keys()
        if state.owner:
            keys.add(state.owner)
    keys |= {
        commit["public_key"]
        for r in committers
        if isinstance(commit := r.body.get("recovery_key"), Mapping)
    }
    return keys


def _over_cap(
    entries: Mapping[str, VerifiedRecord],
    order: list[str],
    roots: set[str],
    held: list[VerifiedRecord],
    keys: _Keys,
) -> set[str]:
    """Root entries by keys not members now that would take them past MAX_DEPARTED_ENTRIES.

    The caller leaves placed non-join entries and what they build on out of `roots`, and placed
    held non-joins aren't counted: a departed key's real history (and what members built on
    it) is never capped, however much it floods afterwards.
    A departed key's entry also brings in the never-seen keys' entries under it, so those count
    against its cap too (each counted once), or one kept entry could carry endless junk.
    """
    graph = {r.hash: r for r in held} | dict(entries)
    counts: Counter[str] = Counter()
    charged: set[str] = set()
    for record in held:  # what each departed key already brought in: unplaced entries, joins
        # Only anchored keys: a junk key's walk would charge the chain below to itself.
        # Placed non-joins are its real history (a long-lived member's), never charged.
        departed = record.author in keys.anchored and record.author not in keys.members
        unplaced = record.hash not in keys.placed or record.body["op"] in JOIN_OPS
        if departed and unplaced:
            chain = _new_junk(graph, record.hash, keys.anchored, charged)
            counts[record.author] += 1 + len(chain)
            charged.update(chain)
    over: set[str] = set()
    for entry_hash in order:
        author = entries[entry_hash].author
        if entry_hash not in roots or author in keys.members:
            continue
        chain = _new_junk(graph, entry_hash, keys.anchored, charged)
        if counts[author] + 1 + len(chain) > MAX_DEPARTED_ENTRIES:
            over.add(entry_hash)
            continue
        counts[author] += 1 + len(chain)
        charged.update(chain)
    return over


def _stranger_joins(
    entries: Mapping[str, VerifiedRecord], order: list[str], joins: list[str], keep: set[str]
) -> set[str]:
    """The first MAX_NEW_JOINS of the placed stranger `joins` (parent first) whose parent is
    held, kept or an accepted join: a join on unkept reply entries would carry them in free."""
    pending = set(order)
    accepted: set[str] = set()
    for join in joins:
        parent = entries[join].body["parent"]
        if len(accepted) < MAX_NEW_JOINS and (
            parent not in pending or parent in keep or parent in accepted
        ):
            accepted.add(join)
    return accepted


def _new_junk(
    graph: Mapping[str, VerifiedRecord], start: str, anchored: set[str], charged: set[str]
) -> list[str]:
    """Ancestors of `start` by non-anchored keys, up to the first anchored or counted entry."""
    chain: list[str] = []
    current = graph[start].body["parent"]
    while current in graph and current not in charged and graph[current].author not in anchored:
        chain.append(current)
        current = graph[current].body["parent"]
    return chain


def _tied_keys(records: Iterable[VerifiedRecord]) -> set[str]:
    """Keys a join, a rotate's `new_key` or any recovery commit names: maybe admitted elsewhere.

    Tied keys' entries are only skipped, never stored, so committing keys mints nothing.
    """
    tied: set[str] = set()
    for record in records:
        if record.body["op"] in JOIN_OPS:
            tied.add(record.author)
        elif record.body["op"] == ROTATE_OP:
            tied.add(record.body["new_key"])
        if isinstance(commit := record.body.get("recovery_key"), Mapping):
            tied.add(commit["public_key"])  # create, recovery_commit or a rotate's next key
    return tied
