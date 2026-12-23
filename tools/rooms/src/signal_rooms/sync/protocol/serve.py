"""Server: answer one inbox item from a peer.

Part of sync/protocol. Order for every frame: rate check, then the wire parser with our policy
(who the sender is in the frame's room, whether that frame type is allowed) before the body is
decoded, then the registered handler under the room's lock. A refused or malformed frame counts
an offense against the sender (see guard.py); a handler's ValueError is an honest error reply.
"""

import contextlib
import logging
from collections.abc import Callable, Mapping

from signal_rooms.sync.guard import PeerGuard, who_of
from signal_rooms.sync.peers import PeerKind, classify
from signal_rooms.sync.protocol.policy import Registration, Sender, refusal
from signal_rooms.sync.rooms import RoomSet
from signal_rooms.wire import FrameError, encode_error, encode_reply, parse_request

logger = logging.getLogger(__name__)


class Server:
    """Turns an inbox item into a reply frame; never raises on a peer's input."""

    def __init__(
        self,
        rooms: RoomSet,
        guard: PeerGuard,
        registry: dict[str, Registration],
        paired: Callable[[], Mapping[str, str]],
        on_heard: Callable[[str], None] = lambda node: None,
    ) -> None:
        self._on_heard = on_heard
        self._rooms = rooms
        self._guard = guard
        self._registry = registry
        self._paired = paired

    def _who(self, node: str) -> str:
        """The guard's name for a node: its identity key if any room knows it, else the node."""
        for room in self._rooms.all(dms=True):
            peer = room.peers.get(node)
            if peer is not None:
                return who_of(node, peer.guard_key)
        return who_of(node, None)

    def _sender(self, node: str, room_id: str | None) -> Sender:
        """Classify `node` for the frame's room (a room-less frame: member if in any room)."""
        if room_id is None:
            peers = (room.peers.get(node) for room in self._rooms.all(dms=True))
            member = any(peer is not None and peer.kind is PeerKind.MEMBER for peer in peers)
            return Sender(node, None, PeerKind.MEMBER if member else PeerKind.NONE, None)
        room = self._rooms.get(room_id)
        if room is None:
            return Sender(node, None, PeerKind.NONE, None, room_id)
        peer = classify(room, node, self._paired())
        return Sender(node, peer.key, peer.kind, room, room_id)

    def handle(self, item: dict) -> bytes:
        """The reply frame for one inbox item (`node_id` and `frame` come from the sidecar)."""
        node = item["node_id"]
        who = self._who(node)
        words = self._guard.admit_request(who)
        if words is not None:
            return encode_error(words)
        seen: list[Sender] = []

        def policy(frame_type: str, room_id: str | None) -> str | None:
            seen.append(self._sender(node, room_id))
            return refusal(self._registry.get(frame_type), seen[0])

        try:
            request = parse_request(item["frame"], policy)
        except FrameError as error:  # refused by policy, or malformed
            self._guard.offense(who)
            return encode_error(str(error))
        self._on_heard(node)  # it reached us, so it is reachable
        return self._answer(request, seen[0])

    def _answer(self, request, sender: Sender) -> bytes:
        """Run the handler (under the room's lock) and encode its reply."""
        handler = self._registry[request.frame_type].handler
        room_lock = sender.room.lock if sender.room else contextlib.nullcontext()
        try:
            with room_lock:
                body = handler(request, sender)
        except ValueError as error:
            return encode_error(str(error))
        try:
            return encode_reply(request.frame_type, body)
        except FrameError:
            logger.warning("sync: a %s reply was too big to send", request.frame_type)
            return encode_error("reply too big")
