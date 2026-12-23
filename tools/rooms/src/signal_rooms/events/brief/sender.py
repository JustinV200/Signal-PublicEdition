"""BriefSender: put pending events in the owner's brief through the `brief` CLI, capped and retried.

Part of events/brief. Only the real install's state folder ever runs the real CLI: proofs and
tests use another state folder, where entries go to a file (SIGNAL_ROOMS_BRIEF_LOG) or nowhere.
"""

import json
import logging
import os
import sqlite3
import subprocess
import threading
import time
from collections.abc import Callable
from pathlib import Path

from signal_rooms import paths
from signal_rooms.events.brief.entry import brief_args
from signal_rooms.events.feed import EventFeed
from signal_rooms.events.model import Event, is_own_removal
from signal_rooms.events.store import BRIEF_DONE, BRIEF_GAVE_UP, BRIEF_NONE, EventStore
from signal_rooms.programs import program

log = logging.getLogger(__name__)

BRIEF_LOG_ENV = "SIGNAL_ROOMS_BRIEF_LOG"
TIMEOUT_S = 60.0
ROOM_CAP_PER_HOUR = 20
JOIN_CAP_PER_HOUR = 10  # anyone holding a code can send a join request
# Members cause these at will, so they share one cap; every other kind has its own.
MEMBER_KINDS = ("mention", "overlap", "conflict")
MAX_TRIES = 3
RETRY_AFTER_S = 60.0
BATCH = 100
_HOUR_S = 3600

# Runs one `brief` command (the arguments after `brief`); raises when it failed.
Runner = Callable[[list[str]], None]


def run_brief_cli(args: list[str]) -> None:
    """Run the real brief tool in its own uv project.

    Raises:
        RuntimeError: it exited non-zero.
        OSError, subprocess.TimeoutExpired: it couldn't be run.
    """
    project = paths.REPO_ROOT / "tools" / "brief"
    done = subprocess.run(
        [program("uv"), "run", "--project", str(project), "--frozen", "--no-sync", "brief", *args],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=TIMEOUT_S,
        env={**os.environ, "PYTHONUTF8": "1"},
        cwd=paths.REPO_ROOT,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if done.returncode != 0:
        raise RuntimeError(f"brief exited {done.returncode}: {done.stderr.strip()}")


def pick_runner(state_dir: Path) -> Runner:
    """The real CLI only for the real install; otherwise the test log file, or nothing."""
    if state_dir.resolve() == paths.DEFAULT_STATE_DIR.resolve():
        return run_brief_cli
    target = os.environ.get(BRIEF_LOG_ENV)

    def record(args: list[str]) -> None:
        if target:
            with open(target, "a", encoding="utf-8") as file:
                file.write(json.dumps(args) + "\n")

    return record


class BriefSender:
    """Sends each pending event once; the cap and the retries are per event."""

    def __init__(
        self,
        store: EventStore,
        feed: EventFeed,
        runner: Runner,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._store = store
        self._feed = feed
        self._runner = runner
        self._clock = clock
        self._failed: dict[int, tuple[int, float]] = {}  # seq -> (tries, next try at)
        # seq -> (event, BRIEF_* state) the database wouldn't take. The event still reads as
        # pending there, so this is what stops the brief getting it again.
        self._unrecorded: dict[int, tuple[Event, int]] = {}

    def send_pending(self, stop: threading.Event | None = None) -> None:
        """One pass over the oldest pending events, ending early once `stop` is set."""
        for event, state in list(self._unrecorded.values()):
            if (stop is not None and stop.is_set()) or not self._record(event, state):
                break  # one refused write means the rest would be too
        for event in self._store.pending_brief(BATCH):
            if stop is not None and stop.is_set():
                return  # an entry sent while the database closes would be sent again
            if event.seq in self._unrecorded:
                continue
            try:
                self._send(event)
            except sqlite3.Error as error:  # not the event's fault: it stays pending
                log.warning("events: can't read the feed for event %s: %s", event.seq, error)
            except Exception:  # one unusable event must not block the ones behind it
                log.exception("events: can't put event %s in the brief", event.seq)
                self._record(event, BRIEF_GAVE_UP)

    def _record(self, event: Event, state: int) -> bool:
        """Write what became of the entry; False when it could only be kept in memory, to be
        written later."""
        try:
            self._store.brief_result(event, state)
        except sqlite3.Error as error:
            if event.seq not in self._unrecorded:
                log.warning("events: can't record brief entry %s yet: %s", event.seq, error)
            self._unrecorded[event.seq] = (event, state)
            return False
        self._unrecorded.pop(event.seq, None)
        return True

    def _send(self, event: Event) -> None:
        tries, not_before = self._failed.get(event.seq, (0, 0.0))
        if self._clock() < not_before:
            return
        args = brief_args(self._feed.to_json(event), self._feed.own_key)
        if not self._store.is_pending(event):  # withdrawn while the entries before it were sent
            return
        if args is None:
            self._record(event, BRIEF_NONE)
        elif self._over_cap(event):
            self._record(event, BRIEF_GAVE_UP)
        else:
            self._run(event, args, tries + 1)

    def _over_cap(self, event: Event) -> bool:
        """Whether the room already had its share of such entries in the hour before this one.

        Our own removal is never held back.
        """
        if is_own_removal(event.kind, event.data):
            return False
        kinds = MEMBER_KINDS if event.kind in MEMBER_KINDS else (event.kind,)
        cap = JOIN_CAP_PER_HOUR if event.kind == "join_request" else ROOM_CAP_PER_HOUR
        unrecorded = sum(
            state == BRIEF_DONE
            and other.room == event.room
            and other.kind in kinds
            and event.seen_at - _HOUR_S < other.seen_at <= event.seen_at
            for other, state in self._unrecorded.values()
        )
        return self._store.brief_count(event, kinds, _HOUR_S) + unrecorded >= cap

    def _run(self, event: Event, args: list[str], tries: int) -> None:
        try:
            self._runner(args)
        except (RuntimeError, OSError, subprocess.TimeoutExpired) as error:
            if tries < MAX_TRIES:
                self._failed[event.seq] = (tries, self._clock() + RETRY_AFTER_S)
                return
            log.warning("events: gave up putting event %s in the brief: %s", event.seq, error)
            state = BRIEF_GAVE_UP
        else:
            state = BRIEF_DONE
        self._failed.pop(event.seq, None)
        self._record(event, state)
