"""Puller: ask one peer for the log entries and items we lack in one room.

Part of sync/protocol. Runs on the ticker thread only (it sends; the inbox thread never does).
Steps: swap `heads`; fetch missing log entries in rounds (the server sends ancestors we lack, so
a long log arrives in a few rounds); then, if we and the peer are both members of a live room,
fetch items per author and by hash. A bad record or reply counts an offense and ends the pull;
an error reply doesn't (it may be our stale view); a dead link ends it as "unreachable", and a
send that ran out its timeout or a pull past its deadline as "took too long" (the ticker backs
such a peer off). Each send's timeout is cut to the time left before the pull's deadline, so a
slow peer can't hold the ticker thread past it.
"""

import logging
import time
from collections.abc import Callable
from typing import Any, NamedTuple

from signal_rooms.sidecar import MsgLink, SidecarError
from signal_rooms.store import FolderGone
from signal_rooms.sync.guard import PeerGuard, who_of
from signal_rooms.sync.peers import Peer, PeerKind
from signal_rooms.sync.rooms import (
    OpenRoom,
    after_rows,
    fetch_hashes,
    is_caught_up,
    wanted_entries,
)
from signal_rooms.wire import FrameError, Reply, encode_request, parse_reply

logger = logging.getLogger(__name__)

HEADS_TIMEOUT_MS = 10_000
FETCH_TIMEOUT_MS = 20_000
MAX_LOG_ROUNDS = 64
MAX_ITEM_ROUNDS = 32
PULL_DEADLINE_S = 60.0  # one pull never holds the ticker thread longer than this
NON_MEMBER_PULL_S = 15.0  # the same for a pending, kicked or paired peer (it syncs the log only)
WANT_LIMIT = 256
UNREACHABLE = "unreachable"
TOO_SLOW = "took too long"


class PullReport(NamedTuple):
    """How a pull went: ok, what it added, bad records seen, and the error words if it stopped.

    `caught_up`: the peer was a member and we now hold all it showed us (wants.is_caught_up).
    """

    ok: bool
    entries: int
    items: int
    bad: int
    error: str | None
    caught_up: bool = False


class _Stop(Exception):
    """A pull ends early; `report` says why."""

    def __init__(self, error: str, bad: int = 0) -> None:
        super().__init__(error)
        self.error, self.bad = error, bad


class Puller:
    """Pulls from peers over `link()` (None while the sidecar is down)."""

    def __init__(self, guard: PeerGuard, link: Callable[[], MsgLink | None]) -> None:
        self._guard = guard
        self._link = link

    def pull(self, room: OpenRoom, peer: Peer) -> PullReport:
        """Sync `room` from `peer`; never raises on the peer's behavior."""
        link = self._link()
        if link is None:
            return PullReport(False, 0, 0, 0, "the connection service isn't running")
        counts: dict[str, float] = {
            "entries": 0, "items": 0, "bad": 0, "deadline": time.monotonic() + _limit(peer)
        }  # fmt: skip
        try:
            self._run(link, room, peer, counts)
        except _Stop as stop:
            counts["bad"] += stop.bad
            return PullReport(False, *_ints(counts), stop.error)
        except FolderGone as error:  # raising would drop the other rooms' queued jobs
            return PullReport(False, *_ints(counts), str(error))
        except SidecarError as error:
            logger.info("sync: %s unreachable: %s", peer.node[:12], error)
            return PullReport(False, *_ints(counts), UNREACHABLE)
        return PullReport(True, *_ints(counts), None, bool(counts.get("caught_up")))

    def _ask(
        self, link: MsgLink, room: OpenRoom, peer: Peer, frame: tuple[str, dict], deadline: float
    ) -> dict[str, Any]:
        """Send one request (by monotonic time `deadline` at the latest); return the ok reply body.

        Raises:
            _Stop: an error reply (no offense), a malformed one (an offense) or no time left.
            SidecarError: the peer couldn't be reached.
        """
        frame_type, body = frame
        timeout_ms = _timeout_ms(frame_type, deadline)
        started = time.monotonic()
        try:
            raw = link.send(
                peer.node, encode_request(frame_type, room.room_id, body), timeout_ms=timeout_ms
            )
        except SidecarError:
            if time.monotonic() - started >= timeout_ms / 1000:
                raise _Stop(TOO_SLOW) from None  # it ran out the clock rather than refusing
            raise
        try:
            reply: Reply = parse_reply(raw["frame"], frame_type)
        except FrameError as error:
            self._guard.offense(who_of(peer.node, peer.guard_key))
            raise _Stop(f"bad reply: {error}", 1) from error
        if not reply.ok or reply.body is None:
            raise _Stop(reply.error or "refused")
        return reply.body

    def _run(self, link: MsgLink, room: OpenRoom, peer: Peer, counts: dict[str, float]) -> None:
        content = room.content_open()
        # Item heads go to members only: a pending, paired or kicked peer gets the log alone.
        share_items = content and peer.kind is PeerKind.MEMBER
        heads = {"log": room.tips(), "items": room.item_heads() if share_items else []}
        theirs = self._ask(link, room, peer, ("heads", heads), counts["deadline"])
        skipped = self._pull_log(link, room, peer, theirs["log"], counts)
        current = room.peers.get(peer.node)  # the log may have changed what the peer is
        if room.content_open() and current is not None and current.kind is PeerKind.MEMBER:
            self._pull_items(link, room, current, theirs["items"], counts)
        # Only a member is sent items, so nothing seen while we are out vouches for our numbers.
        is_member = room.own_status() == "member"
        if is_member and current is not None and current.kind is PeerKind.MEMBER:
            counts["caught_up"] = is_caught_up(room, theirs, skipped)

    def _pull_log(
        self, link: MsgLink, room: OpenRoom, peer: Peer, tips: list[str], counts: dict[str, float]
    ) -> set[str]:
        skipped: set[str] = set()  # entries the gate skipped; not asked for again in this pull
        for _ in range(MAX_LOG_ROUNDS):
            want = wanted_entries(room, tips, skipped)
            if not want:
                break
            body = {"hashes": want, "have": room.tips()}
            reply = self._ask(link, room, peer, ("want_entries", body), counts["deadline"])
            vetted = room.add_entries(reply["entries"], want)
            counts["entries"] += len(vetted.records)
            skipped |= vetted.skipped
            self._check_bad(peer, vetted.bad)
            if not vetted.records:
                break
        return skipped

    def _pull_items(
        self, link: MsgLink, room: OpenRoom, peer: Peer, heads: list[dict], counts: dict[str, float]
    ) -> None:
        targets = {head["author"]: head["aseq"] for head in heads}
        rows = {row["author"]: row["aseq"] for row in after_rows(room, heads)}
        for _ in range(MAX_ITEM_ROUNDS):
            hashes = fetch_hashes(room, peer.node, time.monotonic())
            after = [{"author": a, "aseq": n} for a, n in rows.items() if n < targets.get(a, 0)]
            if not after and not hashes:
                return
            body = {"after": after, "hashes": hashes, "limit": WANT_LIMIT}
            reply = self._ask(link, room, peer, ("want_items", body), counts["deadline"])
            result = room.receive_items(reply["items"])
            counts["items"] += result.added
            self._check_bad(peer, result.bad)
            for author, top in result.tops.items():
                if author in rows:
                    rows[author] = max(rows[author], top)
            if result.added == 0:
                return

    def _check_bad(self, peer: Peer, bad: int) -> None:
        """A peer that sends records that fail verification is an offender: count it and stop."""
        if bad:
            self._guard.offense(who_of(peer.node, peer.guard_key))
            raise _Stop(f"{bad} bad records", bad)


def _ints(counts: dict[str, float]) -> tuple[int, int, int]:
    """(entries, items, bad) as whole numbers for a PullReport."""
    return int(counts["entries"]), int(counts["items"]), int(counts["bad"])


def _limit(peer: Peer) -> float:
    """How long a pull from `peer` may run: members get longer (they also send items)."""
    return PULL_DEADLINE_S if peer.kind is PeerKind.MEMBER else NON_MEMBER_PULL_S


def _timeout_ms(frame_type: str, deadline: float) -> int:
    """The frame's timeout, cut to what is left before `deadline` (raises _Stop if none is)."""
    left_ms = int((deadline - time.monotonic()) * 1000)
    if left_ms <= 0:
        raise _Stop(TOO_SLOW)
    return min(HEADS_TIMEOUT_MS if frame_type == "heads" else FETCH_TIMEOUT_MS, left_ms)
