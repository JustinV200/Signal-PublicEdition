"""Who may exchange WIP in a room: online full-trust members, by fingerprint.

Part of code/bundle/transfer. A peer's fingerprint always comes from the key the room's log
binds to its node, never from a frame.
"""

from signal_rooms.code.bundle.model import WIP_MODE
from signal_rooms.identity import fingerprint
from signal_rooms.sync import OpenRoom, Peer, PeerKind, SyncEngine


def fingerprint_of(key_hex: str) -> str:
    """The identity fingerprint of a public key given as hex."""
    return fingerprint(bytes.fromhex(key_hex))


def wip_open(room: OpenRoom) -> bool:
    """Whether WIP flows now: we are a joined member (not still joining), content is open and we
    run at full trust."""
    return room.index_status == "member" and room.content_open() and room.own_mode() == WIP_MODE


def is_wip_member(room: OpenRoom, node: str, key: str | None) -> bool:
    """Whether `node` is still a full-trust member bound to `key` (a rebind or kick says no)."""
    peer = room.peers.get(node)
    return (
        wip_open(room)
        and peer is not None
        and peer.kind is PeerKind.MEMBER
        and key is not None
        and peer.key == key
        and room.mode_of(key) == WIP_MODE
    )


def wip_peers(engine: SyncEngine, room: OpenRoom) -> list[Peer]:
    """The members to offer to: full trust on their side, and not marked offline."""
    return [
        peer
        for peer in engine.targets(room)
        if peer.kind is PeerKind.MEMBER
        and peer.key is not None
        and room.mode_of(peer.key) == WIP_MODE
        and not engine.ticker.is_offline(peer.node)
    ]


def allowed_fingerprints(room: OpenRoom) -> frozenset[str] | None:
    """Fingerprints whose WIP refs may stay; None when the room isn't open (don't prune yet).

    Empty when we ourselves aren't at full trust, so a mode drop clears every peer ref.
    """
    if not room.content_open():
        return None
    if room.own_mode() != WIP_MODE:
        return frozenset()
    return frozenset(
        fingerprint_of(peer.key)
        for peer in room.peers.values()
        if peer.kind is PeerKind.MEMBER and peer.key and room.mode_of(peer.key) == WIP_MODE
    )
