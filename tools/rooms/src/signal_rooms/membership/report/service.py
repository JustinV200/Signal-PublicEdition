"""ReportService: sends our report to each room's members and keeps theirs.

Part of membership/report. `handle` is the rpc handler (inbox thread); `tick` runs on the report
worker; the rest serve the routes. Nothing is sent until our join is complete (see `_send`).
"""

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_rooms.checks import CheckError
from signal_rooms.identity import fingerprint
from signal_rooms.membership.join import (
    JoinDeps,
    JoinError,
    has_record,
    load_record,
    names_from_log,
)
from signal_rooms.membership.join.invite import call_rpc
from signal_rooms.membership.report import optin
from signal_rooms.membership.report.build import (
    NO_FACTS,
    build_report,
    report_hash,
    too_big,
)
from signal_rooms.membership.report.cleanup import LIVE_STATUSES, forget_gone
from signal_rooms.membership.report.collect import (
    BackgroundCollector,
    Start,
    collect_facts,
    start_thread,
)
from signal_rooms.membership.report.errors import ReportError
from signal_rooms.membership.report.ledger import SendLedger
from signal_rooms.membership.report.received import ReceivedReports
from signal_rooms.membership.report.schema import METHOD, check_report
from signal_rooms.membership.report.sharing import (
    may_send,
    membership_of,
    room_sharing,
    still_member,
)
from signal_rooms.store import RoomEntry, StoreError, get_room, load_rooms
from signal_rooms.sync import ROOM_NOT_READY, OpenRoom, Peer, PeerKind, Sender

log = logging.getLogger(__name__)


class ReportService:
    """One install's join reports, both directions."""

    def __init__(
        self,
        deps: Callable[[], JoinDeps],
        state_dir: Path,
        collect: Callable[[Path], dict[str, Any]] = collect_facts,
        start: Start = start_thread,
    ) -> None:
        self._deps = deps
        self._state_dir = state_dir
        self._collector = BackgroundCollector(collect, NO_FACTS, start)
        self._received = ReceivedReports(state_dir, lambda: deps().clock())
        self._ledger = SendLedger()
        self._opt_in_lock = threading.RLock()  # held to read, change or drop saved ticks

    def handle(self, args: dict[str, Any], sender: Sender) -> dict[str, Any]:
        """The `join_report` rpc. The author is the link's `sender.key`, never a field.

        Raises:
            ValueError: a bad or too frequent report (in words).
        """
        try:
            report = check_report(args)
        except CheckError as error:
            raise ValueError(str(error)) from error
        assert sender.room_id is not None and sender.key is not None  # members only (rpc policy)
        room = self._deps().engine.rooms.get(sender.room_id)
        if room is None:
            raise ValueError("that room isn't open here")
        membership = membership_of(room, room.own_key, sender.key)
        self._received.accept(sender.room_id, sender.key, report, membership)
        return {}

    def tick(self) -> None:
        """Start a collection if stale, send where due, drop what belongs to rooms we left, save."""
        deps = self._deps()
        try:
            rooms = load_rooms(self._state_dir)
        except (OSError, StoreError) as error:
            log.warning("report: can't read the rooms index: %s", error)
            return
        if any(room.status in LIVE_STATUSES for room in rooms):  # nothing to report with no room
            home = deps.rooms_home if deps.rooms_home.is_dir() else self._state_dir
            self._collector.refresh(home, deps.clock)
        for entry in rooms:  # U48: DM rooms send no join report and must be skipped here
            if entry.status not in LIVE_STATUSES:
                continue
            try:
                self._tick_room(deps, entry.room_id)
            except Exception:  # one bad room must not stop the others
                log.exception("report: room %s failed", entry.room_id)
        with self._opt_in_lock:
            forget_gone(self._state_dir, self._received, self._ledger)
        self._received.flush()

    def mine(self, room_id: str) -> dict[str, Any]:
        """Our report as the room would get it, whether it is being sent, and our opt-in.

        `report` is None only while this PC's facts are still being collected.

        Raises:
            ReportError: no such room, it isn't open yet, or the saved choices can't be read.
        """
        room = self._open_room(room_id)
        opt_in = self._load_opt_in(room)
        ready = self._collector.facts is not None
        return {
            "report": self._build(room, opt_in) if ready else None,
            "sending": may_send(room),
            "opt_in": opt_in.to_json(),
        }

    def list_reports(self, room_id: str) -> list[dict[str, Any]]:
        """The members' reports: `{key, fingerprint, name, at, report}`, by key.

        Raises:
            ReportError: no such room, or it isn't open yet.
        """
        room = self._open_room(room_id)
        self._drop_stale_reports(room)
        names = names_from_log(room)
        return [
            {
                "key": key,
                "fingerprint": fingerprint(bytes.fromhex(key)),
                "name": names.get(key),
                "at": e["at"],
                "report": e["report"],
            }
            for key, e in sorted(self._received.for_room(room_id).items())
        ]

    def save_opt_in(self, room_id: str, change: dict[str, Any]) -> dict[str, Any]:
        """Change only the given opt-in keys and return the saved opt-in.

        Raises:
            ReportError: the room isn't pending or joined, the saved choices can't be read, a
                value is refused, or it won't fit.
        """
        with self._opt_in_lock:
            if self._entry(room_id).status not in LIVE_STATUSES:
                raise ReportError("You're not in this room.")
            room = self._open_room(room_id)
            # Read once: if we leave from here on, this save belongs to what we left.
            membership = membership_of(room, room.own_key)
            try:
                old = optin.load_opt_in(self._state_dir, room_id, membership)
            except ReportError as error:
                raise ReportError(optin.UNREADABLE_ON_SAVE) from error
            new = optin.updated(old, change)
            sharing = room_sharing(self._state_dir, self._deps().engine, room)
            if too_big(self._collector.facts or NO_FACTS, old, new, sharing):
                raise ReportError(
                    "That's too much to share, so nothing was changed. Pick fewer files or "
                    "shorter text. To stop sharing something, untick it on its own."
                )
            optin.save_opt_in(self._state_dir, room_id, new, membership)
            return new.to_json()

    def _entry(self, room_id: str) -> RoomEntry:
        entry = get_room(self._state_dir, room_id)
        if entry is None:
            raise ReportError("No such room.")
        return entry

    def _open_room(self, room_id: str) -> OpenRoom:
        """The room as sync holds it. Without its log we can't tell which membership the saved
        ticks and reports belong to, so a room that isn't open is refused, not read as empty."""
        self._entry(room_id)
        room = self._deps().engine.rooms.get(room_id)
        if room is None:
            raise ReportError(ROOM_NOT_READY)
        return room

    def _load_opt_in(self, room: OpenRoom) -> optin.OptIn:
        """What we ticked in this membership of the room; deletes what we ticked in another.

        Raises:
            ReportError: the saved choices can't be read.
        """
        with self._opt_in_lock:
            membership = membership_of(room, room.own_key)
            return optin.load_opt_in(self._state_dir, room.room_id, membership)

    def _opt_in(self, room: OpenRoom) -> optin.OptIn:
        """`_load_opt_in` for sending: nothing is ticked while the file can't be read."""
        try:
            return self._load_opt_in(room)
        except ReportError as error:
            log.warning("report: sharing nothing ticked for now: %s", error)
            return optin.OptIn()

    def _drop_withdrawn_ticks(self, room_id: str) -> None:
        """A declined request that is still pending keeps the room `pending`, so its ticks go
        here; pairing again skips the summary and would otherwise send them."""
        if not has_record(self._state_dir, room_id):  # load_record waits on a missing file
            return
        record = load_record(self._state_dir, room_id)
        if record is not None and record.stage == "withdrawn":
            with self._opt_in_lock:
                optin.drop_opt_in(self._state_dir, room_id)

    def _drop_stale_reports(self, room: OpenRoom) -> None:
        """Drop the reports of non-members, and those from before we or the sender last left."""

        def membership(key: str) -> str | None:
            is_member = room.view.has_member(key)
            return membership_of(room, room.own_key, key) if is_member else None

        self._received.drop_stale(room.room_id, membership)

    def _build(self, room: OpenRoom, opt_in: optin.OptIn) -> dict[str, Any]:
        assert self._collector.facts is not None
        sharing = room_sharing(self._state_dir, self._deps().engine, room)
        return build_report(self._collector.facts, opt_in, sharing)

    def _tick_room(self, deps: JoinDeps, room_id: str) -> None:
        self._drop_withdrawn_ticks(room_id)
        room = deps.engine.rooms.get(room_id)
        if room is None:
            return
        self._opt_in(room)  # drops stale ticks even while there is nobody to send to
        self._drop_stale_reports(room)
        peers = {
            peer: membership_of(room, room.own_key, peer.key)
            for peer in deps.engine.targets(room)
            if peer.kind is PeerKind.MEMBER and peer.node != deps.engine.own_node
        }
        self._ledger.keep_only(room_id, {peer.node: name for peer, name in peers.items()})
        for peer, membership in peers.items():
            if not deps.engine.ticker.is_offline(peer.node):
                self._send(deps, room, peer, membership)

    def _send(self, deps: JoinDeps, room: OpenRoom, peer: Peer, membership: str) -> None:
        """Send to one member if due. Ticks are read afresh, so an untick counts at once."""
        if self._collector.facts is None or not may_send(room):
            return
        opt_in = self._opt_in(room)
        slot = (room.room_id, peer.node)
        ticked = report_hash(opt_in.shared())
        if not self._ledger.is_due(slot, ticked, deps.clock()):
            return
        report = self._build(room, opt_in)  # only now: it reads the room's settings
        # The gate and the peer, again, right before it leaves.
        if not may_send(room) or not still_member(room, peer):
            return
        try:
            call_rpc(deps, peer.node, room.room_id, METHOD, report)
        except JoinError as error:
            log.debug("report: not delivered: %s", error)
            self._ledger.failed(slot, membership, ticked, deps.clock())
        else:
            self._ledger.sent(slot, membership, ticked, deps.clock())
