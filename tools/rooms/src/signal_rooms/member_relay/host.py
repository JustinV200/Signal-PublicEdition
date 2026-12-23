"""RelayHost: makes the sidecar match what the room logs and settings say.

Part of member_relay/. Each step stops relays no longer wanted, starts the wanted and changed
ones, and posts the routes to every relay we should use. It fails closed: when a relay can't be
brought up to date (a removed member, say), it is stopped rather than left with the old set.
"""

import logging
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.choices import agreed, read_choices
from signal_rooms.member_relay.admit import drop_former, member_keys, relay_members
from signal_rooms.member_relay.cert import load_or_create_cert
from signal_rooms.member_relay.config import (
    MemberRelayError,
    RelayHostConfig,
    pick_address,
    port_for,
    update_config,
)
from signal_rooms.member_relay.offer import Offer
from signal_rooms.member_relay.offers import OfferBook
from signal_rooms.member_relay.routes import build_routes
from signal_rooms.member_relay.usage import SPENT_WORDS, RelayUsage
from signal_rooms.sidecar import RelayStart, SidecarError
from signal_rooms.store import StoreError
from signal_rooms.sync import SyncEngine

logger = logging.getLogger(__name__)

RETRY_S = 30.0
MAX_STATUS_FAILS = 5  # status calls in a row before the running relays are stopped
PEER_TURN_S = 600.0  # how long a route carries the same 64 of a bigger room


class RelayHost:
    """This PC's member relays and its routes to other members' relays. Thread-safe."""

    def __init__(
        self,
        engine: SyncEngine,
        state_dir: Path,
        book: OfferBook,
        loopback: bool,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._engine = engine
        self._state_dir = state_dir
        self._book = book
        self._loopback = loopback
        self._clock = clock
        self._lock = threading.RLock()
        self._link: Any = None
        self._bad_settings: set[str] = set()
        self._cut_logged = False
        self._routes_refused = False
        self._routes_short = False
        self._usage = RelayUsage(state_dir)
        self._forget(None)

    def _forget(self, link: Any) -> None:
        """A new sidecar (or none) starts empty, so nothing counts as applied."""
        self._link = link
        self._usage.new_link()
        # room id -> (members, bind, ip) as started; None when it may be running in some other way
        self._applied: dict[str, tuple | None] = {}
        self._own: dict[str, Offer] = {}
        self._local: dict[str, str] = {}
        self._errors: dict[str, str] = {}
        self._retry_at: dict[str, float] = {}
        self._reached: set[str] = set()
        self._posted: list[dict] = []
        self._addrs: list[str] | None = None  # the sidecar's last known addresses
        self._status_fails = 0

    def step(self) -> None:
        """One pass (see the module docstring)."""
        with self._lock:
            rooms = {room.room_id: room for room in self._engine.rooms.all()}
            # Every room is read, also ones we're out of: the read is what saves a reset.
            on = {r for r in rooms if self._is_on(r)}
            members = {rid: relay_members(self._engine, room) for rid, room in rooms.items()}
            drop_former(self._book, rooms, members)
            link = self._engine.link()
            if link is not self._link:
                self._forget(link)
            if link is None:
                return
            if self._applied and self._usage.due(self._clock()):
                self._count_usage(link)
            wanted = {r: n for r, n in members.items() if n and r in on}
            # Out of data: run no relay, so no offers either; others' relays stay in use.
            spent = list(wanted) if self._usage.is_spent else []
            if spent:
                wanted = {}
            for room_id in [r for r in self._applied if r not in wanted]:
                self._stop(link, room_id)
            for room_id in [r for r in self._errors if r not in wanted]:
                del self._errors[room_id]
                self._retry_at.pop(room_id, None)
            self._errors.update(dict.fromkeys(spent, SPENT_WORDS))
            if wanted:
                self._start_wanted(link, wanted)
            self._post_routes(link, members)
            self._note_reached(link)

    def _count_usage(self, link: Any) -> None:
        try:
            self._usage.add(link.relay_used_bytes())
        except SidecarError as error:  # counting trouble never stops a relay
            logger.debug("member relay: can't read the data count: %s", error)

    def _is_on(self, room_id: str) -> bool:
        try:
            with agreed(self._engine, room_id) as agreement:
                return read_choices(self._state_dir, room_id, agreement).member_relay
        except StoreError as error:
            if room_id not in self._bad_settings:
                self._bad_settings.add(room_id)
                logger.warning("member relay: off for a room with bad settings: %s", error)
            return False

    def _start_wanted(self, link: Any, wanted: dict[str, frozenset[str]]) -> None:
        try:
            self._addrs = link.status()["direct_addrs"]
            self._status_fails = 0
        except SidecarError as error:
            # One slow answer mustn't stop relays that work: go on with the last addresses.
            self._status_fails += 1
            if self._status_fails >= MAX_STATUS_FAILS:
                for room_id in wanted:
                    self._fail(link, room_id, error)
                return
        addrs = self._addrs
        if addrs is None:
            return
        for room_id, nodes in wanted.items():
            try:
                self._start(link, room_id, nodes, addrs, wanted)
            except (MemberRelayError, SidecarError, OSError) as error:
                self._fail(link, room_id, error)

    def _start(
        self,
        link: Any,
        room_id: str,
        nodes: frozenset[str],
        addrs: list[str],
        wanted: dict[str, frozenset[str]],
    ) -> None:
        """Start or replace one relay if it differs from what runs."""
        config, port = RelayHostConfig(), 0
        if not self._loopback:
            # Read here, after the slow calls, so an /address change made meanwhile is kept.
            config = update_config(self._state_dir, lambda c: port_for(c, room_id, wanted)[0])
            port = config.ports[room_id]
        bind, ip = pick_address(config, port, addrs, self._loopback)
        target = (nodes, bind, ip)
        if self._applied.get(room_id) == target:
            return
        if self._clock() < self._retry_at.get(room_id, float("-inf")):
            if room_id in self._applied:
                self._stop(link, room_id)  # an earlier stop failed: keep trying
            return
        cert = load_or_create_cert(self._state_dir)
        job = RelayStart(room_id, bind, ip, None, cert.cert_der, cert.key_der, tuple(sorted(nodes)))
        reply = link.relay_start(job)
        self._applied[room_id] = target
        self._own[room_id] = Offer(reply["relay_url"], cert.cert_der)
        self._local[room_id] = reply["local_url"]
        self._errors.pop(room_id, None)
        self._retry_at.pop(room_id, None)
        self._reached.discard(room_id)

    def _fail(self, link: Any, room_id: str, error: Exception) -> None:
        """Keep the words, wait before retrying, and don't leave an old member set running."""
        if self._clock() >= self._retry_at.get(room_id, float("-inf")):
            logger.warning("member relay: couldn't run a room's relay: %s", error)
            self._retry_at[room_id] = self._clock() + RETRY_S
            self._applied[room_id] = None  # a failed start may still have started it
        self._errors[room_id] = str(error)
        if room_id in self._applied:
            self._stop(link, room_id)

    def _stop(self, link: Any, room_id: str) -> None:
        """Stop a relay; a failed call stays in `_applied` so the next step tries again."""
        self._own.pop(room_id, None)
        self._local.pop(room_id, None)
        self._reached.discard(room_id)
        try:
            link.relay_stop(room_id)
        except SidecarError as error:
            logger.warning("member relay: couldn't stop a room's relay: %s", error)
            self._applied[room_id] = None
            return
        self._applied.pop(room_id, None)

    def _post_routes(self, link: Any, members: dict[str, frozenset[str]]) -> None:
        routes = self._routes(members)
        if routes != self._posted:
            try:
                kept = link.relay_routes(routes)
            except SidecarError as error:
                self._drop_routes(link, error)
                return
            self._posted = routes
            if kept < len(routes) and not self._routes_short:
                logger.warning("member relay: the sidecar left out %d routes", len(routes) - kept)
            self._routes_short = kept < len(routes)
        self._routes_refused = False

    def _drop_routes(self, link: Any, error: SidecarError) -> None:
        """The new routes didn't go in, so don't keep the old ones (and their pins) either.

        `_posted` never equals the refused list, so the next step tries it again.
        """
        if not self._routes_refused:
            self._routes_refused = True
            logger.warning("member relay: couldn't set the routes: %s", error)
        if not self._posted:
            return
        try:
            link.relay_routes([])
        except SidecarError:
            return  # tried again next step
        self._posted = []

    def _routes(self, members: dict[str, frozenset[str]]) -> list[dict]:
        """Each room's relays, ours first (we must be on it to be reached), then the offers."""
        own_node = self._engine.own_node
        rooms = self._engine.rooms.all()
        rooms.sort(key=lambda r: (r.room_id not in self._own, r.room_id))  # ones we relay first
        queues = []
        for room in rooms:
            room_id = room.room_id
            peers = sorted(members.get(room_id, frozenset()) - {own_node})
            if not peers:
                continue
            own = self._own.get(room_id)
            relays = [(self._local[room_id], own.cert)] if own else []
            keys = member_keys(self._engine, room)
            for key, offer in self._book.current(room_id, keys).items():
                if keys[key] != own_node:
                    relays.append((offer.url, offer.cert))
            queues.append((peers, relays))
        routes, cut = build_routes(queues, int(self._clock() // PEER_TURN_S))
        if cut and not self._cut_logged:
            self._cut_logged = True
            logger.warning("member relay: more relays or members than the sidecar takes")
        return routes

    def _clients(self, link: Any) -> dict[str, list[str]]:
        """Room id -> connected node ids, empty when the sidecar doesn't answer."""
        try:
            return {relay["room_id"]: relay["clients"] for relay in link.relay_list()}
        except SidecarError as error:
            logger.debug("member relay: can't list relays: %s", error)
            return {}

    def _note_reached(self, link: Any) -> None:
        """A client other than us means someone really got through the port."""
        if not set(self._own) - self._reached:
            return
        for room_id, clients in self._clients(link).items():
            if room_id in self._own and any(c != self._engine.own_node for c in clients):
                self._reached.add(room_id)

    def own_offers(self) -> dict[str, Offer]:
        """What we offer the others, by room, for the relays now running."""
        with self._lock:
            return dict(self._own)

    def describe(self, room_id: str) -> dict[str, Any]:
        """One room's relay state, in the shape of `/member_relay/show`."""
        with self._lock:
            running = room_id in self._own
            clients = self._clients(self._link).get(room_id, []) if running else []
            room = self._engine.rooms.get(room_id)
            keys = member_keys(self._engine, room) if room else {}
            return {
                "on": self._is_on(room_id),
                "running": running,
                "url": self._own[room_id].url if running else None,
                "clients": len(clients),
                "reached": room_id in self._reached,
                "error": self._errors.get(room_id),
                "offers": len(self._book.current(room_id, keys)),
            }
