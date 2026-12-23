"""Ticker: the background schedule of sync. Every outbound send happens on this one thread.

Part of sync/. Each step: reload the rooms index (every 5 s), keep the sidecar's admission equal
to the logs (and every 30 s anyway, since a restarted sidecar forgets it; a refused set admits
nobody until one goes in), notice new live links
(a peer that came up gets a pull), start a pull from every reachable member every 30 s (and once
at start), then work through the queued jobs (notifies first, they are short). A peer whose send
failed backs off (30 s, doubling to 5 min) until it reaches us or its link comes up; that isn't
an offense. A peer that answered too slowly (a send ran out its timeout, or the pull its
deadline) backs off the same way, but only a member's link coming up clears that: its own frames
don't, or it could hold this thread most of every drain (a non-member waits out the backoff).
Pending, kicked and paired peers are dialled only on such a prompt, not in the cycle, at most
once per cycle time from the end of their last pull, and a pull from one that takes over 15 s
counts as slow. They get notifies for log entries only, never for items.
"""

import contextlib
import logging
import threading
import time
from collections import deque
from typing import TYPE_CHECKING

from signal_rooms.sidecar import SidecarError
from signal_rooms.store import StoreError
from signal_rooms.sync.peers import Peer, PeerKind, admission
from signal_rooms.sync.protocol import PullReport
from signal_rooms.sync.protocol.pull import NON_MEMBER_PULL_S, TOO_SLOW, UNREACHABLE
from signal_rooms.sync.rooms import OpenRoom
from signal_rooms.wire import encode_request

if TYPE_CHECKING:
    from signal_rooms.sync.engine import SyncEngine

logger = logging.getLogger(__name__)

INDEX_POLL_S = 5.0
LINKS_POLL_S = 5.0
CYCLE_S = 30.0
TICK_S = 0.5
NOTIFY_TIMEOUT_MS = 5000
BACKOFF_CAP_S = 300.0  # an unreachable peer is tried after 30 s, 60 s, ... at most 5 min apart
BACKOFF_DOUBLINGS = 16  # past the cap long before; a bare 2**fails overflows after a few days

Job = tuple[str, str, str]  # ("pull" | "notify", room id, node id)


class Ticker:
    """Owns the work queue and what we know about peers' reachability."""

    def __init__(self, engine: "SyncEngine") -> None:
        self._engine = engine
        self._lock = threading.Lock()
        self._queue: deque[Job] = deque()
        self._queued: set[Job] = set()
        self._wake = threading.Event()
        self._next = {"index": float("-inf"), "links": float("-inf"), "cycle": float("-inf")}
        self._applied: tuple[frozenset[str], bool, int] | None = None
        self._applied_at = float("-inf")
        self._admit_refused = False  # logged once per failing streak
        self._left_out = 0  # nodes over the admission limit, as last logged
        self.links: set[str] = set()  # node ids with a live message link at the last poll
        self._now = 0.0
        self._retry_at: dict[str, float] = {}  # node -> monotonic time to try it again
        self._fails: dict[str, int] = {}  # node -> failed dials in a row
        self._slow: set[str] = set()  # nodes backed off for slowness: only a link-up clears them
        self._prompted_at: dict[str, float] = {}  # non-member node -> when we last pulled it
        self.last_ok: dict[tuple[str, str], float] = {}  # (room, node) -> unix time of last pull

    # ---- queueing (any thread) ----

    def _queue_job(self, kind: str, room_id: str, node: str) -> None:
        job = (kind, room_id, node)
        with self._lock:
            if job not in self._queued:
                self._queued.add(job)
                self._queue.append(job)
        self._wake.set()

    def heard(self, node: str) -> None:
        """A peer reached us: forget its backoff, unless it was backed off for slowness."""
        if node in self._slow:
            return
        self._retry_at.pop(node, None)
        self._fails.pop(node, None)

    def is_offline(self, node: str) -> bool:
        """Whether a recent dial to `node` failed and its retry time hasn't come yet."""
        return self._retry_at.get(node, float("-inf")) > self._now

    def _failed(self, node: str) -> None:
        """A dial to `node` failed: wait twice as long as last time, up to BACKOFF_CAP_S."""
        fails = self._fails.get(node, 0) + 1
        self._fails[node] = fails
        doublings = min(fails - 1, BACKOFF_DOUBLINGS)
        self._retry_at[node] = self._now + min(CYCLE_S * 2**doublings, BACKOFF_CAP_S)
        # A first failure is retried in the very next cycle: 30 s from the pull's end would
        # just miss it and leave a minute's gap.
        if fails == 1 and self._next["cycle"] > self._now:
            self._retry_at[node] = self._next["cycle"]

    def on_behind(self, room_id: str, node: str) -> None:
        """A peer's tips show something we lack (or its link came up): pull from it soon."""
        self.heard(node)
        self._queue_job("pull", room_id, node)

    def queue_notify(self, room_id: str, log: bool = True) -> None:
        """Tell the room's targets that we have something new.

        `log`: a log entry, so every target (pending and kicked peers sync the log, but only
        over a live link: they reach us, we don't dial them); an item alone goes to members
        only. Paired peers aren't targets and get no notifies.
        """
        room = self._engine.rooms.get(room_id)
        for peer in self._engine.targets(room) if room else []:
            if peer.kind is PeerKind.MEMBER or (log and peer.node in self.links):
                self._queue_job("notify", room_id, peer.node)

    def queue_pulls(self, room_id: str | None = None, force: bool = False) -> int:
        """Queue a pull from every member of the room (or of every room); returns the count.

        Pending and kicked peers (log only) are dialled only when they reach us, when their link
        comes up, or on `force` (a user's sync now): never in the 30 s cycle.
        """
        count = 0
        for room in self._engine.rooms.all(dms=True):
            if room_id not in (None, room.room_id):
                continue
            for peer in self._engine.targets(room):
                if not force and peer.kind is not PeerKind.MEMBER:
                    continue
                if force:
                    self.heard(peer.node)
                self._queue_job("pull", room.room_id, peer.node)
                count += 1
        return count

    # ---- the loop (ticker thread) ----

    def run(self, stop: threading.Event) -> None:
        """Step until `stop` is set; a failed step is logged and the loop carries on."""
        while not stop.is_set():
            try:
                self.step(time.monotonic())
            except Exception:  # one bad step must not end sync for good
                logger.exception("sync: tick failed")
            self._wake.wait(TICK_S)
            self._wake.clear()

    def step(self, now: float) -> None:
        """One pass of the schedule at monotonic time `now`."""
        self._now = now
        if now >= self._next["index"]:
            self._next["index"] = now + INDEX_POLL_S
            if self._engine.rooms.reload():
                self.queue_pulls()
        self._admit(now)
        if now >= self._next["links"]:
            self._next["links"] = now + LINKS_POLL_S
            self._poll_links()
        if now >= self._next["cycle"]:
            self._next["cycle"] = now + CYCLE_S
            self.queue_pulls()
        self._drain()

    def _poll_links(self) -> None:
        """A node whose link just came up is reachable again: pull from it.

        A slow non-member stays backed off: it could drop and redial its link at will.
        """
        link = self._engine.link()
        if link is None:
            return
        try:
            nodes = {entry["node_id"] for entry in link.links()}
        except SidecarError as error:
            logger.debug("sync: can't list links: %s", error)
            return
        new, self.links = nodes - self.links, nodes
        for room in self._engine.rooms.all(dms=True):
            for node in new:
                peer = self._engine.peer_for(room, node)
                if peer is None:
                    continue
                if peer.kind is PeerKind.MEMBER:
                    self._slow.discard(node)  # a fresh link earns a slow member another try
                self.on_behind(room.room_id, node)

    def _admit(self, now: float) -> None:
        """Make the sidecar admit exactly the nodes the logs name (and close hello, A16)."""
        link = self._engine.link()
        engine = self._engine
        wanted = admission(
            engine.rooms.all(dms=True), engine.paired(), engine.own_node, engine.is_blocked
        )
        if link is None or wanted is None:
            return
        if wanted[2] != self._left_out:
            self._left_out = wanted[2]
            if wanted[2]:
                logger.warning("sync: too many nodes: %d aren't admitted", wanted[2])
        applied = (wanted[0], wanted[1], id(link))
        if applied == self._applied and now - self._applied_at < CYCLE_S:
            return
        try:
            link.admit(sorted(wanted[0]), wanted[1])
        except SidecarError as error:
            if not self._admit_refused:
                self._admit_refused = True
                logger.warning("sync: can't set the admitted nodes: %s", error)
            self._applied = None
            # Fail closed: the old set may still admit someone since removed.
            with contextlib.suppress(SidecarError):  # logged above; tried again next step
                link.admit([], False)
            return
        self._admit_refused = False
        self._applied, self._applied_at = applied, now

    def admitted(self) -> tuple[int, bool | None]:
        """(how many nodes are admitted, hello_open) as last applied; (0, None) before that."""
        if self._applied is None:
            return 0, None
        return len(self._applied[0]), self._applied[1]

    def _drain(self) -> None:
        """Run every queued job; jobs queued meanwhile wait for the next step."""
        with self._lock:
            jobs = sorted(self._queue, key=lambda job: job[0] != "notify")  # short sends first
            self._queue.clear()
            self._queued.clear()
        for kind, room_id, node in jobs:
            room = self._engine.rooms.get(room_id)
            peer = self._engine.peer_for(room, node) if room else None
            if peer is None or self.is_offline(node):
                continue
            if kind == "pull":
                if not self._too_soon(peer):
                    self.pull(room, peer)  # type: ignore[arg-type]
            else:
                self._notify(room, peer)  # type: ignore[arg-type]

    def _too_soon(self, peer: Peer) -> bool:
        """Whether a non-member's last pull ended less than CYCLE_S ago (it can prompt at will)."""
        last = self._prompted_at.get(peer.node, float("-inf"))
        return peer.kind is not PeerKind.MEMBER and self._now - last < CYCLE_S

    # ---- sends ----

    def pull(self, room: OpenRoom, peer: Peer) -> PullReport:
        """Pull from `peer` and record how reachable it is."""
        started = time.monotonic()
        report = self._engine.puller.pull(room, peer)
        elapsed = time.monotonic() - started
        self._now += elapsed  # a backoff starts when the pull ended
        if peer.kind is not PeerKind.MEMBER:
            self._prompted_at[peer.node] = self._now
            if elapsed > NON_MEMBER_PULL_S:  # answering just inside each timeout is still slow
                report = report._replace(ok=False, error=TOO_SLOW)
        if report.ok:
            self._slow.discard(peer.node)  # it answered in time after all
            self.heard(peer.node)
            self.last_ok[room.room_id, peer.node] = time.time()
            if report.caught_up and peer.key is not None:
                self._count_caught_up(room, peer.key)
        elif report.error in (UNREACHABLE, TOO_SLOW):
            if report.error == TOO_SLOW:
                self._slow.add(peer.node)
            self._failed(peer.node)
        return report

    def _count_caught_up(self, room: OpenRoom, member: str) -> None:
        """After a restore: note a member we're level with, and release the room once that is
        everyone the log now shows."""
        hold = self._engine.rooms.hold
        if hold.is_released(room.room_id):
            return
        try:
            hold.mark_seen(room.room_id, member)
            if room.other_members() <= hold.seen(room.room_id):
                hold.release(room.room_id)
        except (StoreError, OSError) as error:  # the room stays held; the next pull tries again
            logger.warning("sync: can't update the restore hold: %s", error)

    def _notify(self, room: OpenRoom, peer: Peer) -> None:
        """Tell one peer our tips; a dead link marks it offline, nothing is retried."""
        link = self._engine.link()
        if link is None:
            return
        items = room.own_item_head() if peer.kind is PeerKind.MEMBER and room.content_open() else []
        frame = encode_request("notify", room.room_id, {"log": room.tips(), "items": items})
        try:
            link.send(peer.node, frame, timeout_ms=NOTIFY_TIMEOUT_MS)
        except SidecarError as error:
            logger.debug("sync: notify to %s failed: %s", peer.node[:12], error)
            self._failed(peer.node)
