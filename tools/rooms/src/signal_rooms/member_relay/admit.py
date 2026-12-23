"""Who counts for a room's relay: its current members, read from the log only.

Part of member_relay/. Never pending, paired, kicked or blocked peers.
"""

from signal_rooms.member_relay.offers import OfferBook
from signal_rooms.sync import OpenRoom, PeerKind, SyncEngine


def member_keys(engine: SyncEngine, room: OpenRoom) -> dict[str, str]:
    """Identity key -> node id for every current member, our own included, best ranked first.

    Empty unless we are a member of a live room ourselves.
    """
    with room.lock:
        if room.index_status != "member" or not room.content_open():
            return {}
        return {
            peer.key: peer.node
            for peer in sorted(room.peers.values(), key=lambda p: (p.rank, p.node))
            if peer.kind is PeerKind.MEMBER and peer.key and not engine.is_blocked(peer)
        }


def relay_members(engine: SyncEngine, room: OpenRoom) -> frozenset[str]:
    """The node ids the room's relay admits and dials (see `member_keys`)."""
    return frozenset(member_keys(engine, room).values())


def drop_former(
    book: OfferBook, rooms: dict[str, OpenRoom], members: dict[str, frozenset[str]]
) -> None:
    """Forget the offers, addresses and all, of anyone who isn't a member any more.

    `members` is each room's `relay_members`; a room we're out of keeps none.
    """
    for room_id, room in rooms.items():
        with room.lock:
            keys = set(room.view.current().members) if members[room_id] else set()
        book.keep(room_id, keys)
