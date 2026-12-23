"""The delete brake's state: which missing files may be posted as deleted, and which wait.

Part of files/brake. A file is missing when it is recorded, gone from a folder we could list, and
not excused as a rename. Deletes wait until nothing new has gone missing for a while; then, if
much of the folder is missing, they are held until a person says yes. What must survive a restart
is in `BrakeMemo` (`files.json`); the clocks are in memory and start again. The owner
(`FileSync.lock`) serialises the methods; `held` is replaced, never changed, so it may be read
without the lock.
"""

import hashlib
import json
import time
from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from signal_rooms.files.sync_state import BrakeMemo, SyncRecord

SETTLE_S = 10.0  # deletes go out once nothing new has gone missing for this long
PATIENCE_S = 60.0  # with fewer than HOLD_MIN missing, a file missing this long goes out anyway
HOLD_MIN = 20  # this many missing files, and at least half of the baseline, wait for an OK


@dataclass(frozen=True)
class HeldDelete:
    """One delete waiting for an OK. `version` is the room's item for the file at the last scan
    (the posted delete's base is what we had, so a newer one makes a conflict)."""

    key: str
    path: str
    version: str


@dataclass(frozen=True)
class HeldList:
    """The deletes a person can say yes to, sorted by path."""

    items: tuple[HeldDelete, ...] = ()

    @property
    def keys(self) -> frozenset[str]:
        """The path keys held."""
        return frozenset(item.key for item in self.items)

    @property
    def digest(self) -> str:
        """sha256 of `[[path, version], ...]`: names exactly this list."""
        pairs = sorted([item.path, item.version] for item in self.items)
        return hashlib.sha256(json.dumps(pairs).encode()).hexdigest()


@dataclass(frozen=True)
class Sighting:
    """What one scan saw, by path key.

    Attributes:
        files: The files on disk.
        records: The sync record after this scan's new files were recorded.
        absent: Recorded files gone from folders we could list, each with the item its delete
            stands for.
        known: The recorded keys before this scan changed anything.
        room: Every key the room has a version of, True when the room has deleted it.
    """

    files: Mapping[str, object]
    records: Mapping[str, SyncRecord]
    absent: Mapping[str, str]
    known: frozenset[str]
    room: Mapping[str, bool]


@dataclass(frozen=True)
class _Gone:
    since: float  # when it was first missed; -inf for a file that was already held
    moved_to: str | None  # the new path that showed up with its content in that same scan


class DeleteBrake:
    """The clocks and the hold of one room."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        """`clock` counts seconds and never goes back."""
        self.clock = clock
        self.reset()

    def reset(self) -> None:
        """Forget everything: the record this was about is gone."""
        self.restore(BrakeMemo())

    def restore(self, memo: BrakeMemo) -> None:
        """Go on from the saved values; every clock starts again."""
        self._baseline = None if memo.baseline is None else set(memo.baseline)
        self._held = set(memo.held)
        self._damaged = memo.damaged
        self.pause()

    @property
    def memo(self) -> BrakeMemo:
        """What must survive a restart."""
        baseline = None if self._baseline is None else frozenset(self._baseline)
        return BrakeMemo(baseline, frozenset(self._held), self._damaged)

    def is_held(self, key: str) -> bool:
        """True while the delete of this key waits for an OK."""
        return key in self._held

    def pause(self) -> None:
        """We couldn't look: every clock starts again and nothing is offered. What was held
        stays held."""
        self._gone: dict[str, _Gone] = {}
        self._missing: set[str] = set()
        self._renamed: set[str] = set()  # gone, but excused because their new path is there
        self._quiet_from = 0.0  # when something new last went missing
        self.held = HeldList()

    def judge(self, seen: Sighting) -> list[str]:
        """Take in one scan; returns the keys to post as deleted now, and replaces `held`."""
        now = self.clock()
        # A file that is back, or no longer recorded, leaves the hold.
        self._held &= seen.records.keys() - seen.files.keys()
        self._gone = self._track(seen, now)
        # A renamed file isn't missing, as long as its new path is still there.
        renamed = {key for key, gone in self._gone.items() if gone.moved_to in seen.files}
        renamed -= self._held
        missing = self._gone.keys() - renamed
        if missing - self._missing:
            self._quiet_from = now
        self._missing, self._renamed = set(missing), renamed
        self._follow_episode(seen, renamed, missing)
        # A big loss is held without waiting for quiet, or one busy file would stop it. Only what
        # has been missing a while: a rebuild's files are back sooner. The rest wait, unposted.
        if len(missing) >= HOLD_MIN and 2 * len(missing) >= self._counted(seen):
            self._held |= {key for key in missing if now - self._gone[key].since >= SETTLE_S}
        free = self._may_go(missing - self._held, len(missing), now)
        self.held = self._offer(seen, now)
        moved = {key for key in renamed if now - self._gone[key].since >= SETTLE_S}
        return sorted(free | moved)

    def _follow_episode(self, seen: Sighting, renamed: set[str], missing: set[str]) -> None:
        """Note the baseline when files start to go missing, drop it when none is, and pull
        newly missing files into a hold that is already on."""
        if self._damaged:  # we can't tell what was held: hold a big loss, whatever the half
            self._damaged = False
            if len(missing) >= HOLD_MIN:
                self._held |= missing
        if missing and self._baseline is None:
            # An earlier rename's old record is a second copy of a file, not one more file.
            copies = {key for key in renamed if self._gone[key].moved_to in seen.known}
            self._baseline = set(seen.known - copies)
        elif not missing and not self._held:
            self._baseline = None
        # A held file under a folder we can't list shows no list to answer: it pulls nothing in.
        if self._held & self._gone.keys():
            self._held |= missing

    def _counted(self, seen: Sighting) -> int:
        """How many files "half" is measured against: those in the room when the episode began
        that still are. What the room deleted meanwhile leaves the baseline for good."""
        if self._baseline is None:
            return 0
        self._baseline -= {key for key in self._baseline if seen.room.get(key)}
        return sum(key in seen.room for key in self._baseline)

    def _may_go(self, free: set[str], missing: int, now: float) -> set[str]:
        """Which of the `free` (not held) files are due, out of `missing` files in all."""
        if now - self._quiet_from >= SETTLE_S:
            return free
        if missing >= HOLD_MIN:
            return set()  # still going: wait until it stops
        return {key for key in free if now - self._gone[key].since >= PATIENCE_S}

    def _offer(self, seen: Sighting, now: float) -> HeldList:
        """The held files that have settled and are still missing from a folder we could list."""
        items = (
            HeldDelete(key, seen.records[key].path, seen.absent[key])
            for key in self._held & self._gone.keys()
            if now - self._gone[key].since >= SETTLE_S
        )
        return HeldList(tuple(sorted(items, key=lambda item: item.path)))

    def _track(self, seen: Sighting, now: float) -> dict[str, _Gone]:
        """The clocks of what is absent now. A first miss is paired with a new path of the same
        content, one new path for one absent file."""
        twins: dict[tuple[str, int], list[str]] = defaultdict(list)
        for key in sorted(seen.records.keys() - seen.known):
            record = seen.records[key]
            twins[record.sha256, record.size].append(key)
        gone = {}
        for key in sorted(seen.absent):
            if key in self._gone:
                gone[key] = self._gone[key]
                continue
            record = seen.records[key]
            new = twins.get((record.sha256, record.size))
            since = float("-inf") if key in self._held else now
            gone[key] = _Gone(since, new.pop(0) if new else None)
        return gone

    def posted(self, posted: set[str]) -> None:
        """These deletes were posted: they are no longer held or missing. When nothing is left
        missing the episode is over, so what goes next is measured against what is left now."""
        self._held -= posted
        self._missing -= posted
        for key in posted:
            gone = self._gone.pop(key, None)
            if self._baseline is not None and key in self._baseline:
                self._baseline.discard(key)
                if key in self._renamed:  # the file is still in the room, under its new name
                    self._baseline.add(gone.moved_to)
        if not self._held and not self._missing:
            self._baseline = None
        self.held = HeldList(tuple(item for item in self.held.items if item.key not in posted))
