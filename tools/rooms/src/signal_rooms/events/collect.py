"""Collector: walk the member rooms and put what is new in the feed.

Part of events/. A room is skipped while its counts and warnings are unchanged, with a full pass
every FULL_PASS_S because an item whose fields arrive late changes no count.
"""

import logging
import time
from collections.abc import Callable
from dataclasses import replace

from signal_rooms.daemon.context import DaemonContext
from signal_rooms.events.feed import EventFeed
from signal_rooms.events.model import HISTORY_KINDS, SELF_DATED_KINDS, Found, RoomRow
from signal_rooms.events.sources import (
    SOURCES,
    Known,
    RoomFacts,
    RoomMemory,
    accepted_items,
    conflict_rows,
    conflicts,
    gather,
    room_changes,
    room_warnings,
)
from signal_rooms.events.store import EventStore
from signal_rooms.store import StoreError, load_rooms
from signal_rooms.sync import OpenRoom

log = logging.getLogger(__name__)

FULL_PASS_S = 30.0
HISTORY_WINDOW_S = 300  # items this much older than the baseline are history, not news


class Collector:
    """One pass over the rooms per `tick`."""

    def __init__(
        self,
        context: DaemonContext,
        feed: EventFeed,
        store: EventStore,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._context = context
        self._feed = feed
        self._store = store
        self._clock = clock
        # room -> (signature, when by the monotonic clock: the wall clock can be set back)
        self._passed: dict[str, tuple[object, float]] = {}
        self._memory: dict[str, RoomMemory] = {}
        self._broken: set[tuple[str, str]] = set()  # (room, source) already logged as failing

    def tick(self) -> None:
        """Collect every open room; does nothing until sync, room_content and chat exist."""
        components = self._context.components
        if any(components.get(name) is None for name in ("sync", "room_content", "chat")):
            return
        rooms = components["sync"].rooms.all()
        still_open = {room.room_id for room in rooms}
        self._memory = {r: memory for r, memory in self._memory.items() if r in still_open}
        try:
            self._forget_gone(still_open)
        except Exception:  # retried next tick
            log.exception("events: can't clear out rooms that are gone")
        self._store.scrub()
        for room in rooms:
            try:
                self._tick_room(room)
            except Exception:  # one bad room must not stop the others
                self._log_failure(room.room_id, "the pass")
            else:
                self._broken.discard((room.room_id, "the pass"))

    def _forget_gone(self, still_open: set[str]) -> None:
        """Clear out followed rooms that have no pass any more: a deleted local copy, or one we
        are out of and can't open. An unreadable index, or a room of ours that merely didn't
        open, clears nothing."""
        try:
            entries = load_rooms(self._context.state_dir)
        except StoreError as error:
            log.warning("events: can't read the rooms index: %s", error)
            return
        ours = still_open | {entry.room_id for entry in entries if entry.status != "removed"}
        for room_id in self._store.followed_rooms():
            if room_id not in ours:
                self._store.forget_room(room_id)

    def _log_failure(self, room_id: str, what: str) -> None:
        """Log the current exception once per failing streak, not on every tick."""
        if (room_id, what) not in self._broken:
            self._broken.add((room_id, what))
            log.exception("events: %s failed on room %s", what, room_id[:8])

    def _tick_room(self, room: OpenRoom) -> None:
        warnings = room_warnings(self._context, room.room_id)
        signature = (room.summary(), room.index_status, warnings)
        now = time.monotonic()
        previous = self._passed.get(room.room_id)
        if previous and previous[0] == signature and now - previous[1] < FULL_PASS_S:
            return
        if self.collect_room(room):  # else it goes again on the next tick
            self._passed[room.room_id] = (signature, now)

    def collect_room(self, room: OpenRoom) -> bool:
        """Run every source on the room; False when it needs another pass right away, because a
        source failed or left work over.

        A room is followed from the first pass where we are a member, and stays followed once it
        has ended. After we leave or are removed, one last pass reports our own kick, then the
        room's text is removed and it is forgotten, so a rejoin takes a new baseline.
        """
        now = int(self._clock())
        last = self._last_facts(room.room_id, now)
        # The admin worker may mark the index "ended" before we have read the room's last news.
        ended = room.index_status == "ended" and last is not None
        member = (room.index_status == "member" or ended) and room.own_status() == "member"
        if room.view.room_id is None or (not member and last is None):
            return True
        memory = self._memory.setdefault(room.room_id, RoomMemory())
        known = Known(last, self._store.active_conflicts(room.room_id), memory)
        facts = gather(self._context, room, known, now)
        since = now if last is None else last.since
        found, failed = self._run_sources(facts)
        # Read after the sources, so everything they found was accepted no later than this.
        accepted = accepted_items(room)
        if not member:  # its join requests and changes are no longer our business
            found = [item for item in found if item.kind == "kick" and item.data["is_me"]]
        # Saved with the first events, so a failed or cut-off first pass is a first pass again.
        self._add(room.room_id, found, since, _row(facts, since) if last is None else None)
        self._store.withdraw(room.room_id, accepted)
        if member:
            self._remember(facts, since, failed)
        elif not failed:  # only after its events are stored
            self._store.forget_room(room.room_id)
        return not failed and not memory.intents.behind

    def _last_facts(self, room_id: str, now: int) -> RoomRow | None:
        """The room's stored row. A baseline later than now was taken while the PC clock was
        ahead; it is lowered, or everything until then would count as history."""
        last = self._store.room_facts(room_id)
        if last is not None and last.since > now:
            last = replace(last, since=now)
            self._store.set_room_facts(room_id, last)
        return last

    def _add(self, room_id: str, found: list[Found], since: int, baseline: RoomRow | None) -> None:
        """Store the finds, keeping history quiet; `baseline` is set on the first pass only."""
        quiet = SELF_DATED_KINDS if baseline is None else HISTORY_KINDS
        silent = {
            item.key for item in found if item.kind in quiet and item.ts < since - HISTORY_WINDOW_S
        }
        self._feed.add(room_id, found, silent, baseline)

    def _run_sources(self, facts: RoomFacts) -> tuple[list[Found], set]:
        """What every source found, and the sources that raised."""
        found: list[Found] = []
        failed: set = set()
        for source in SOURCES:
            try:
                found += source(facts)
            except Exception:  # retried next tick; nothing is marked seen
                self._log_failure(facts.room_id, source.__name__)
                failed.add(source)
            else:
                self._broken.discard((facts.room_id, source.__name__))
        return found, failed

    def _remember(self, facts: RoomFacts, since: int, failed: set) -> None:
        """Save the facts after their events are in, so a crash repeats and never loses."""
        row = _row(facts, since)
        if room_changes not in failed and row != facts.last:
            self._store.set_room_facts(facts.room_id, row)
        if conflicts in failed:
            return
        for repo, warnings in facts.warnings.items():
            self._store.set_conflicts(facts.room_id, repo, conflict_rows(warnings))


def _row(facts: RoomFacts, since: int) -> RoomRow:
    return RoomRow(since, facts.state.mode, facts.state.owner, facts.state.ended)
