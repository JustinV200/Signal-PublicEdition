"""SyncEngine: the daemon's `sync` component, which keeps every room's log and items in step.

Part of sync/. It owns the open rooms, the guard, the frame registry, the pull side and the
ticker, and exposes what other units need: post items (`content`), append log entries made on this
install, queue syncs, register more frame types, and report status. The inbox loop (inbox.py)
feeds it frames; nothing here blocks that thread on a peer.
"""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from signal_rooms.identity import LoadedIdentity
from signal_rooms.sidecar import MsgLink
from signal_rooms.sync.content_api import RoomContentApi
from signal_rooms.sync.guard import PeerGuard, who_of
from signal_rooms.sync.peers import Peer, PeerKind, classify
from signal_rooms.sync.protocol import (
    Puller,
    PullReport,
    Registration,
    RpcHandler,
    RpcRouter,
    Server,
    sync_registrations,
)
from signal_rooms.sync.rooms import OpenRoom, RoomSet, has
from signal_rooms.sync.ticker import Ticker
from signal_rooms.wire import FRAME_TYPES

_REACHABLE = (PeerKind.MEMBER, PeerKind.PENDING, PeerKind.KICKED)


class SyncEngine:
    """Syncs every room in `rooms.json` with the other members over the msg link."""

    def __init__(
        self,
        identity: LoadedIdentity,
        state_dir: Path,
        link: Callable[[], MsgLink | None],
        pairing: Callable[[], Any | None],
    ) -> None:
        self.own_node = identity.endpoint_id
        self.link = link
        self._pairing = pairing
        self.rooms = RoomSet(state_dir, identity.identity_public_key)
        self.guard = PeerGuard()
        self.ticker = Ticker(self)
        self.content = RoomContentApi(self.rooms, identity, self.posted)
        self._registry = sync_registrations(self.ticker.on_behind)
        self._rpc = RpcRouter()
        self._registry["rpc"] = Registration(self._rpc.handle)
        self.server = Server(self.rooms, self.guard, self._registry, self.paired, self.ticker.heard)
        self.puller = Puller(self.guard, link)

    def paired(self) -> Mapping[str, str]:
        """Joiner node -> room id for peers who just confirmed a join code (from pairing)."""
        host = self._pairing()
        return host.paired() if host is not None else {}

    def is_blocked(self, peer: Peer) -> bool:
        """Whether the guard has blocked this peer."""
        return self.guard.is_blocked(who_of(peer.node, peer.guard_key))

    def targets(self, room: OpenRoom) -> list[Peer]:
        """Peers we pull from and notify: members, pending and kicked, not us, not blocked."""
        peers = room.peers.values()
        return [
            p
            for p in peers
            if p.kind in _REACHABLE and p.node != self.own_node and not self.is_blocked(p)
        ]

    def peer_for(self, room: OpenRoom, node: str) -> Peer | None:
        """The peer we may dial for `node` on a prompt (a notify or a new link): a target, or a
        paired joiner (log only), so a joiner's join request can reach us. None if neither."""
        found = next((p for p in self.targets(room) if p.node == node), None)
        if found is not None or node == self.own_node:
            return found
        peer = classify(room, node, self.paired())
        blocked = peer.kind is PeerKind.PAIRED and self.is_blocked(peer)
        return peer if peer.kind is PeerKind.PAIRED and not blocked else None

    def handle_msg(self, item: dict) -> bytes:
        """The reply frame for one `via == "msg"` inbox item."""
        return self.server.handle(item)

    def register(self, frame_type: str, registration: Registration) -> None:
        """Let a later unit answer `frame_type` (typing, presence, rpc, chunk, rebuild_wip).

        `rpc` is owned by the engine's router: add a method with `register_rpc`, not here.

        Raises:
            ValueError: not a wire frame type, or already registered.
        """
        if frame_type not in FRAME_TYPES:
            raise ValueError(f"{frame_type} isn't a frame type")
        if frame_type in self._registry:
            raise ValueError(f"{frame_type} is already registered")
        self._registry[frame_type] = registration

    def register_rpc(self, method: str, handler: RpcHandler, min_mode: str | None = None) -> None:
        """Answer the rpc `method` (members only, content); both sides need `min_mode` or more.

        Raises:
            ValueError: the method is already registered.
        """
        self._rpc.add(method, handler, min_mode)

    def is_held(self, room_id: str) -> bool:
        """Whether a restore still holds the room. One that isn't open can't show it is alone."""
        room = self.rooms.get(room_id)
        return room.is_held() if room else not self.rooms.hold.is_released(room_id)

    def appended(self, room_id: str) -> None:
        """A log entry was added here: tell every target (members, pending and kicked peers)."""
        self.ticker.queue_notify(room_id)

    def posted(self, room_id: str) -> None:
        """An item was posted here: tell the members (nobody else may fetch items)."""
        self.ticker.queue_notify(room_id, log=False)

    def append_entry(self, room_id: str, record: dict) -> str:
        """Store a log entry made on this install, notify the room and return its hash.

        Raises:
            ValueError: no such room, the room is held, or the entry is refused (in words).
        """
        room = self.rooms.get(room_id)
        if room is None:
            raise ValueError("no such room")
        if words := room.held_words():  # the backstop: the signers ask before they sign
            raise ValueError(words)
        entry_hash = room.append(record)
        self.appended(room_id)
        return entry_hash

    def pull_soon(self, room_id: str, node: str) -> None:
        """Queue a pull from one peer (a member, or a paired inviter) at the next tick."""
        self.ticker.on_behind(room_id, node)

    def last_pull_ok(self, room_id: str, node: str) -> float | None:
        """Unix time of our last good pull of the room from `node`, or None."""
        return self.ticker.last_ok.get((room_id, node))

    def sync_now(self, room_id: str | None = None) -> int:
        """Queue a pull from every peer of the room (or of every room); returns how many."""
        return self.ticker.queue_pulls(room_id, force=True)

    def pull(self, room_id: str, node: str) -> PullReport:
        """Pull from one peer now, on this thread (tests and the ticker's own jobs use it)."""
        room = self.rooms.get(room_id)
        if room is None:
            return PullReport(False, 0, 0, 0, "no such room")
        peer = classify(room, node, self.paired())
        if peer.kind is PeerKind.NONE:
            return PullReport(False, 0, 0, 0, "not a peer of this room")
        return self.ticker.pull(room, peer)

    def has(self, room_id: str, hashes: list[str]) -> dict[str, list[str]]:
        """Which of `hashes` we hold as accepted items, and which of those with their fields."""
        room = self.rooms.get(room_id)
        return has(room, hashes) if room else {"accepted": [], "with_fields": []}

    def status(self) -> dict[str, Any]:
        """Admission, blocks and every room's state, for `/sync/status`."""
        admitted, hello_open = self.ticker.admitted()
        return {
            "hello_open": hello_open,
            "admitted": admitted,
            "blocked": self.guard.blocked(),
            "rooms": [self._room_status(room) for room in self.rooms.all()],
        }

    def _room_status(self, room: OpenRoom) -> dict[str, Any]:
        ticker = self.ticker
        peers = [
            {
                "node": p.node,
                "kind": p.kind.value,
                "online": p.node in ticker.links and not ticker.is_offline(p.node),
                "last_pull_ok": ticker.last_ok.get((room.room_id, p.node)),
            }
            for p in room.peers.values()
        ]
        return {**room.summary(), "restore_hold": room.is_held(), "peers": peers}
