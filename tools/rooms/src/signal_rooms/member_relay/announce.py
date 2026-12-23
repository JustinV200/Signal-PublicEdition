"""Announcer: pushes our relay's offer to each current member of its room.

Part of member_relay/. Sends block on the peer, so the worker runs this on its own thread. After
a daemon restart with the relay off nothing is sent: receivers keep a dead offer, which costs
them one failed dial per 40 s until they hear from us again.
"""

import logging
import time
from collections.abc import Callable

from signal_rooms.member_relay.admit import member_keys
from signal_rooms.member_relay.host import RelayHost
from signal_rooms.member_relay.offer import Offer
from signal_rooms.member_relay.routes import take_turns
from signal_rooms.sidecar import SidecarError
from signal_rooms.sync import SyncEngine
from signal_rooms.wire import FrameError, encode_request, parse_reply

logger = logging.getLogger(__name__)

SEND_TIMEOUT_MS = 5000
RETRY_S = 60.0
REPEAT_S = 30 * 60.0


class Announcer:
    """Remembers what each member has acknowledged."""

    def __init__(
        self, engine: SyncEngine, host: RelayHost, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._engine = engine
        self._host = host
        self._clock = clock  # only to time each send
        self._relayed: set[str] = set()  # rooms we relay or relayed since this process started
        # (room id, node) -> ((offer last sent, the entry that had admitted the node), when to
        # send it again). Someone removed forgot our offer; coming back is a new entry.
        self._sent: dict[tuple[str, str], tuple[tuple[Offer | None, str | None], float]] = {}

    def step(self, now: float) -> None:
        """Send whatever is due at monotonic time `now`.

        Rooms take turns, so one room's slow members can't hold up another's. A node sync
        knows to be offline is left for later: it is due as soon as it is heard from again.
        """
        offers = self._host.own_offers()
        self._relayed |= set(offers)
        started = self._clock()
        queues = [self._due(room_id, offers.get(room_id), now) for room_id in sorted(self._relayed)]
        for room_id, node, offer, admitted in take_turns(queues):
            # Looked up again right before each send: earlier sends take time.
            if node not in self._members(room_id) or self._engine.ticker.is_offline(node):
                continue
            wait = REPEAT_S if self._send(room_id, node, offer) else RETRY_S
            ended = now + self._clock() - started
            self._sent[room_id, node] = ((offer, admitted), ended + wait)

    def _due(
        self, room_id: str, offer: Offer | None, now: float
    ) -> list[tuple[str, str, Offer | None, str | None]]:
        """The room's `(room, node, offer, admitting entry)` sends that are due."""
        due = []
        for node, admitted in sorted(self._members(room_id).items()):
            last = self._sent.get((room_id, node))
            if last is None or last[0] != (offer, admitted) or now >= last[1]:
                due.append((room_id, node, offer, admitted))
        return due

    def _members(self, room_id: str) -> dict[str, str | None]:
        """The room's current members, us excluded: node -> the log entry that admitted it."""
        room = self._engine.rooms.get(room_id)
        if room is None:
            return {}
        with room.lock:
            keys = member_keys(self._engine, room)
            admitted = room.view.current().admitted if keys else {}
            return {n: admitted.get(k) for k, n in keys.items() if n != self._engine.own_node}

    def _send(self, room_id: str, node: str, offer: Offer | None) -> bool:
        """One `relay_offer` rpc; True once the member acknowledged it."""
        link = self._engine.link()
        if link is None:
            return False
        args = {"offer": None if offer is None else offer.to_json()}
        try:
            frame = encode_request("rpc", room_id, {"method": "relay_offer", "args": args})
            raw = link.send(node, frame, timeout_ms=SEND_TIMEOUT_MS)
            return parse_reply(raw["frame"], "rpc").ok
        except (SidecarError, FrameError) as error:
            logger.debug("member relay: couldn't tell a member: %s", error)
            return False
