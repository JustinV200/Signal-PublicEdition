"""Steps the join tests share: create a room, pair, confirm, vote. No pytest import.

U13b-3's invite tests reuse them. Each takes a `JoinCluster` and settles the fake network.
"""

from fakes.join_cluster import JoinCluster, JoinNode

from signal_rooms.membership.join import (
    Confirmation,
    advance,
    build_summary,
    confirm_join,
    create_room,
    join_by_code,
    make_code,
    pending_requests,
    vote,
)
from signal_rooms.pairing import JoinOptions
from signal_rooms.store import get_room

FAST = JoinOptions(timeout_s=5, retry_s=0.05)
EMAIL = "member@example.com"


def new_room(cluster: JoinCluster, mode: str = "full_trust") -> tuple[str, str]:
    """A creates "Proof room"; returns (room id, a fresh code text)."""
    room = create_room(cluster["a"].deps, "Proof room", mode).room
    return room, make_code(cluster["a"].deps, room)["code"]


def pair(cluster: JoinCluster, name: str, code: str) -> str:
    """`name` pairs with `code` and pulls the room's log; returns the room id."""
    status = join_by_code(cluster[name].deps, code, FAST)
    cluster.settle()
    return status["room"]


def confirm(cluster: JoinCluster, name: str, room: str, trust: bool = True) -> dict:
    """`name` reads the summary as it is now and confirms it."""
    deps = cluster[name].deps
    summary = build_summary(deps, room)["hash"]
    return confirm_join(deps, room, Confirmation(summary, EMAIL, True, trust))


def approve(cluster: JoinCluster, voter: str, room: str, joiner: JoinNode, choice="approve"):
    """`voter` votes on the joiner's request (settles first so the request has arrived)."""
    cluster.settle()
    cards = pending_requests(cluster[voter].deps, room)
    card = next(c for c in cards if c["joiner"]["key"] == joiner.key)
    vote(cluster[voter].deps, room, card["request"], choice)
    cluster.settle()


def stage(cluster: JoinCluster, name: str, room: str) -> str:
    """`name`'s join stage once the network has settled."""
    cluster.settle()
    return advance(cluster[name].deps, room)["stage"]


def index_status(cluster: JoinCluster, name: str, room: str) -> str:
    """The room's status in `name`'s rooms index."""
    return get_room(cluster[name].install.state_dir, room).status
