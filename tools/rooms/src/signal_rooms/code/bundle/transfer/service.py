"""WipService: the daemon's `wip` component. Snapshots, offers, receives and prunes WIP bundles.

Part of code/bundle/transfer. One thread (`run`) does all the work: it takes jobs the inbox
handlers queued, and every TICK_S seconds snapshots the repos that are due, offers new bundles,
and prunes refs of members who left. Tests call `run_once(now)` instead. Nothing here runs on the
inbox thread except `linked`, `may_serve`, `out_dir` and `enqueue`.
"""

import logging
import threading
import time
from pathlib import Path

from signal_rooms.choices import agreed
from signal_rooms.code.bundle.repo import prune_out
from signal_rooms.code.bundle.transfer.incoming import Intake
from signal_rooms.code.bundle.transfer.jobs import JobQueue, OfferJob, RebuildJob
from signal_rooms.code.bundle.transfer.outgoing import Outbox
from signal_rooms.code.bundle.transfer.peers import fingerprint_of, wip_open
from signal_rooms.code.bundle.transfer.pruning import prune_round
from signal_rooms.code.bundle.transfer.triggers import Triggers
from signal_rooms.code.conflicts import (
    ConflictError,
    ConflictWarning,
    check_conflicts,
    warning_text,
)
from signal_rooms.code.repos import LINKS_FILE_NAME, LinkedRepo, RepoError, links_in_force
from signal_rooms.code.snapshot import remote_main
from signal_rooms.paths import room_state_dir
from signal_rooms.sync import OpenRoom, SyncEngine

logger = logging.getLogger(__name__)

TICK_S = 5.0
POLL_S = 1.0  # how long the thread waits for a job before it re-checks `stop`
PRUNE_EVERY_S = 30.0
OUT_FOLDER = "wip_out"
_NEVER = float("-inf")


class WipService:
    """Shares this member's WIP with the room's full-trust members and keeps theirs."""

    def __init__(self, engine: SyncEngine, state_dir: Path, identity_key: str) -> None:
        self.engine = engine
        self.state_dir = state_dir
        self.own_fp = fingerprint_of(identity_key)
        self._jobs = JobQueue()
        self._triggers = Triggers()
        self._outbox = Outbox(self)
        self._intake = Intake(self)
        self._warnings: dict[tuple[str, str], tuple[ConflictWarning, ...]] = {}
        self._ticked_at = _NEVER
        self._pruned_at = _NEVER

    # ---- inbox-thread API: reads and queueing only ----

    def linked(self, room_id: str, repo_id: str) -> LinkedRepo | None:
        """The room's linked repo with this id, or None (a bad links file is logged)."""
        return self.stamped(room_id, repo_id)[1]

    def stamped(self, room_id: str, repo_id: str) -> tuple[str | None, LinkedRepo | None]:
        """`linked`, with the mode agreement it was read under."""
        stamp, repos = self._links(room_id)
        return stamp, next((repo for repo in repos if repo.id == repo_id), None)

    def may_serve(self, room_id: str, node: str, repo_id: str, commit: str) -> bool:
        """Whether `node` may pull the bundle of `commit`: we offer it under today's rules."""
        return self._outbox.holds(room_id, node, repo_id, commit)

    def out_dir(self, room_id: str) -> Path:
        """The folder holding this room's outgoing bundles."""
        return room_state_dir(self.state_dir, room_id) / OUT_FOLDER

    def enqueue(self, key: tuple, job: OfferJob | RebuildJob) -> None:
        """Queue a job for the service thread.

        Raises:
            ValueError: the queue is full ("busy").
        """
        self._jobs.put(key, job)

    # ---- public ----

    def nudge(self, room_id: str) -> None:
        """Snapshot this room's repos at the next tick."""
        self._triggers.nudge(room_id)

    def warnings(self) -> dict[tuple[str, str], tuple[ConflictWarning, ...]]:
        """The latest conflict warnings by (room id, repo id), as a copy."""
        return dict(self._warnings)

    def check(self, room_id: str, repo: LinkedRepo) -> None:
        """Run the conflict check on a repo and log only the warnings that are new."""
        main = remote_main(repo)
        if main is None:
            return
        try:
            found = tuple(check_conflicts(repo, self.own_fp, main))
        except ConflictError as error:
            logger.warning("wip: room %s repo %s: %s", room_id[:8], repo.id, error)
            return
        key = (room_id, repo.id)
        for warning in set(found) - set(self._warnings.get(key, ())):
            logger.info("wip: %s", warning_text(warning, str))
        self._warnings[key] = found

    def run(self, stop: threading.Event) -> None:
        """Work until `stop` is set; a failing job or room is logged and never ends the loop."""
        while not stop.is_set():
            job = self._jobs.take(POLL_S)
            if job is not None:
                self._handle(job, time.monotonic())
            now = time.monotonic()
            if now - self._ticked_at >= TICK_S:
                self.tick(now)

    def run_once(self, now: float) -> None:
        """Handle every queued job, then one tick at `now` (tests drive the service with this)."""
        for job in self._jobs.drain():
            self._handle(job, now)
        self.tick(now)

    def tick(self, now: float) -> None:
        """Snapshot and offer what is due in every WIP-open room; prune now and then."""
        self._ticked_at = now
        for room in self.engine.rooms.all():
            # The read is what saves a reset, and a room that is closed to us has no other
            # reader. Without it, a lowering or kick later voided would turn sharing back on.
            stamp, repos = self._links(room.room_id)
            self._outbox.drop_stale(room.room_id, stamp, repos)
            if wip_open(room):
                self._tick_room(room, stamp, repos, now)
        if now - self._pruned_at >= PRUNE_EVERY_S:
            self._pruned_at = now
            self._prune()

    # ---- the thread's own work ----

    def _links(self, room_id: str) -> tuple[str | None, list[LinkedRepo]]:
        # Most rooms link nothing: don't pay read_text's missing-file rechecks on every tick.
        if not (room_state_dir(self.state_dir, room_id) / LINKS_FILE_NAME).exists():
            return None, []
        try:
            with agreed(self.engine, room_id) as agreement:
                stamp = None if agreement is None else agreement.mode
                return stamp, links_in_force(self.state_dir, room_id, agreement)
        except RepoError as error:
            logger.warning("wip: room %s: %s", room_id[:8], error)
            return None, []

    def _handle(self, job: OfferJob | RebuildJob, now: float) -> None:
        try:
            if isinstance(job, OfferJob):
                self._intake.receive(job, now)
            else:
                self._outbox.rebuild(job, now)
        except Exception:  # one bad job must not stop the loop
            logger.exception("wip: a %s job failed", type(job).__name__)

    def _tick_room(
        self, room: OpenRoom, stamp: str | None, repos: list[LinkedRepo], now: float
    ) -> None:
        due = {repo.id for repo in self._triggers.due(room, repos, now)}
        for repo in repos:
            try:
                if repo.id in due:
                    self._outbox.offer_repo(room, repo, stamp, now)
                else:  # a peer that came online late gets the cached bundle
                    self._outbox.send_cached(room, repo, now)
            except Exception:  # one bad repo must not stop the others
                logger.exception("wip: room %s repo %s failed", room.room_id[:8], repo.id)

    def _prune(self) -> None:
        try:
            prune_round(self.engine, self.state_dir)
            for room in self.engine.rooms.all():
                prune_out(self.out_dir(room.room_id), self._outbox.keep_files(room.room_id))
        except Exception:  # pruning is housekeeping: never let it stop the service
            logger.exception("wip: pruning failed")
