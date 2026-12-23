"""Who each node is in a room, and which nodes the sidecar may admit.

Part of sync/. A node is classified from the log and the pairing host only, never from anything
inside a frame: the sender's node id comes from the authenticated link. Kinds: MEMBER (a current
member's bound device), PENDING (a join request's device, up to 16 per room), KICKED (a kicked
key's device just before the kick), PAIRED (a joiner who just confirmed a code), NONE (a
stranger).
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from signal_rooms.content import LogView
from signal_rooms.log import LogStore
from signal_rooms.log.rules.state import STATUS_PENDING, JoinRequest, RoomState

if TYPE_CHECKING:
    from signal_rooms.sync.rooms import OpenRoom

MAX_PENDING_PEERS = 16  # open join requests per room that get a peer (see _open_requests)
# The sidecar refuses a longer `/v1/admit` list (MAX_ADMITTED in sidecar/src/api_msg.rs).
MAX_ADMITTED = 512


class PeerKind(StrEnum):
    """What a node is to one room."""

    MEMBER = "member"
    PENDING = "pending"
    PAIRED = "paired"
    KICKED = "kicked"
    NONE = "none"


# Who gets a room's places first when not everyone fits (see admission).
_ADMIT_ORDER = (PeerKind.MEMBER, PeerKind.PAIRED, PeerKind.PENDING, PeerKind.KICKED)


@dataclass(frozen=True)
class Peer:
    """A node, the identity key bound to it (None for PAIRED and NONE) and its kind."""

    node: str
    key: str | None
    kind: PeerKind
    # A member's standing: the owner, then managers, then members by when they were admitted.
    rank: tuple[int, int] = field(default=(2, 0), compare=False)

    @property
    def guard_key(self) -> str | None:
        """The key the guard may name this peer by: a member's or kicked key's bound device.

        A pending request's key and node are bound by a pass, but anyone holding a live code
        can mint keys, so pending and paired peers are named by their node instead.
        """
        return self.key if self.kind in (PeerKind.MEMBER, PeerKind.KICKED) else None


def _kicked_node(view: LogView, log: LogStore, key: str) -> str | None:
    """The device `key` had just before its kick, or None when the chain isn't all here."""
    cutoff = view.current().cutoffs.get(key)
    entry = log.get(cutoff.entry) if cutoff else None
    parent = entry.body["parent"] if entry else None
    before = view.state_at(parent) if parent else None
    return before.endpoints.get(key) if before else None


def _member_rank(state: RoomState, key: str) -> tuple[int, int]:
    """Where a member stands when places run out (lower goes first).

    Admission order matters: someone who can override joins could otherwise push the owner
    out with fake members.
    """
    role = 0 if key == state.owner else 1 if key in state.managers else 2
    return role, state.members[key]


def _open_requests(state: RoomState) -> list[JoinRequest]:
    """The MAX_PENDING_PEERS open join requests that get a peer: approved ones first, then by
    lowest request hash, so every replica picks the same.

    Anyone with the (public) code hash can place joins, and each pending peer is admitted and
    pulled from, so without this bound strangers' joins would multiply peers every cycle. The
    rest still sync through members and get their peer once earlier requests close. A stale
    request by a key that is a member now holds no slot.
    """
    open_ = sorted(
        (not request.approvals, request_hash)
        for request_hash, request in state.requests.items()
        if request.status == STATUS_PENDING and request.joiner not in state.members
    )
    return [state.requests[request_hash] for _, request_hash in open_[:MAX_PENDING_PEERS]]


def room_peers(view: LogView, log: LogStore) -> dict[str, Peer]:
    """Every node that counts in this room, by node id.

    Two keys claiming one node: the first claim wins, members before pending before kicked, and
    keys in sorted order, so the answer is the same on every replica. At most
    MAX_PENDING_PEERS join requests count.
    """
    peers: dict[str, Peer] = {}
    if view.room_id is None:
        return peers
    state = view.current()
    bound = [(key, state.endpoints.get(key)) for key in sorted(state.members)]
    ranks: dict[str, tuple[int, int]] = {}  # node -> the best rank of any key claiming it
    for key, node in bound:
        if node is not None:
            rank = _member_rank(state, key)
            ranks[node] = min(rank, ranks.get(node, rank))
    for key, node in bound:
        if node is not None:
            peers.setdefault(node, Peer(node, key, PeerKind.MEMBER, ranks[node]))
    # A direct message's other person, until they join: their join must be able to reach us.
    # Kept after we end it, so someone accepting a stale card learns it is over.
    dm = state.dm
    if dm and dm.partner not in state.members and dm.partner not in state.cutoffs:
        peers.setdefault(dm.node, Peer(dm.node, dm.partner, PeerKind.PENDING))
    for request in _open_requests(state):
        peers.setdefault(request.endpoint, Peer(request.endpoint, request.joiner, PeerKind.PENDING))
    for key in sorted(state.kicked - set(state.members)):
        node = _kicked_node(view, log, key)
        if node is not None:
            peers.setdefault(node, Peer(node, key, PeerKind.KICKED))
    return peers


def classify(room: "OpenRoom", node: str, paired: Mapping[str, str]) -> Peer:
    """`node`'s kind in `room`: from the log, else PAIRED if it just confirmed a code for it.

    A node that just paired wins over a pending request naming it: anyone can file a request
    with another joiner's node, so that claim mustn't hide the joiner.
    """
    peer = room.peers.get(node)
    is_paired = paired.get(node) == room.room_id
    if peer is not None and not (is_paired and peer.kind is PeerKind.PENDING):
        return peer
    if is_paired:
        return Peer(node, None, PeerKind.PAIRED)
    return Peer(node, None, PeerKind.NONE)


def admission(
    rooms: list["OpenRoom"],
    paired: Mapping[str, str],
    own_node: str,
    blocked: Callable[[Peer], bool],
) -> tuple[frozenset[str], bool, int] | None:
    """The sidecar admission: (node ids, hello_open, nodes left out), or None to leave it alone.

    None while there are no rooms and nobody is paired, so an install with no rooms behaves as
    before (hello stays open). Once it has a room, hello_open goes off (A16).

    At most MAX_ADMITTED nodes, or the sidecar would refuse the whole list. Rooms take turns, one
    node each, so a room with very many can't push out another's members; inside a room the
    owner comes first, then managers, members by admission, paired, pending and kicked. Rooms
    we're out of or that ended (only their log still syncs) fill what the live rooms leave. The
    same input always gives the same set.
    """
    if not rooms and not paired:
        return None
    peers: dict[str, list[Peer]] = {room.room_id: list(room.peers.values()) for room in rooms}
    for node, room_id in paired.items():
        peers.setdefault(room_id, []).append(Peer(node, None, PeerKind.PAIRED))
    gone = {room.room_id for room in rooms if _is_gone(room)}
    queues: tuple[list[list[str]], list[list[str]]] = ([], [])  # live rooms, then the others
    for room_id in sorted(peers):
        ranked = sorted(
            (_ADMIT_ORDER.index(p.kind), p.rank, p.node)
            for p in peers[room_id]
            if p.node != own_node and not blocked(p)
        )
        queues[room_id in gone].append([node for *_, node in ranked])
    nodes: set[str] = set()
    for group in queues:
        _take_turns(group, nodes)
    everyone = {node for group in queues for queue in group for node in queue}
    return frozenset(nodes), False, len(everyone - nodes)


def _is_gone(room: "OpenRoom") -> bool:
    """Whether we're out of the room or it has ended (a room we're still joining isn't)."""
    return room.index_status in ("removed", "ended") or room.ended or room.own_status() == "kicked"


def _take_turns(queues: list[list[str]], nodes: set[str]) -> None:
    """Add to `nodes`, one new node per queue in turn, until MAX_ADMITTED or all are in."""
    waiting = [iter(queue) for queue in queues]
    while waiting and len(nodes) < MAX_ADMITTED:
        for queue in list(waiting):
            node = next((n for n in queue if n not in nodes), None)
            if node is None:
                waiting.remove(queue)
            elif len(nodes) < MAX_ADMITTED:
                nodes.add(node)
