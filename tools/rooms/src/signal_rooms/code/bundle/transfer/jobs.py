"""The queue between the inbox thread (which only enqueues) and the WIP service thread.

Part of code/bundle/transfer. Handlers run on the inbox thread under the room's lock and may
never send or run git, so they drop a job here and the service does the work on its own thread.
"""

import threading
from dataclasses import dataclass
from typing import Any

from signal_rooms.code.bundle.model import Offer


@dataclass(frozen=True)
class OfferJob:
    """A peer offered a bundle: `node` and `key` are from the link and the log, not the frame."""

    room_id: str
    node: str
    key: str
    offer: Offer


@dataclass(frozen=True)
class RebuildJob:
    """A peer lacks our base and asks for a snapshot on its commit `have`."""

    room_id: str
    node: str
    key: str
    repo_id: str
    have: str


class JobQueue:
    """A bounded queue where the latest job for a key replaces an older one."""

    def __init__(self, max_jobs: int = 64) -> None:
        self._max = max_jobs
        self._cond = threading.Condition()
        self._jobs: dict[tuple, Any] = {}

    def put(self, key: tuple, job: Any) -> None:
        """Queue `job` under `key`, replacing a queued job with the same key.

        Raises:
            ValueError: the queue is full and `key` is new ("busy").
        """
        with self._cond:
            if key not in self._jobs and len(self._jobs) >= self._max:
                raise ValueError("busy")
            self._jobs[key] = job
            self._cond.notify()

    def take(self, timeout_s: float) -> Any | None:
        """The oldest job, waiting up to `timeout_s` for one; None if there is none."""
        with self._cond:
            if not self._jobs:
                self._cond.wait(timeout_s)
            if not self._jobs:
                return None
            return self._jobs.pop(next(iter(self._jobs)))

    def drain(self) -> list[Any]:
        """Every queued job, oldest first, leaving the queue empty."""
        with self._cond:
            jobs = list(self._jobs.values())
            self._jobs.clear()
            return jobs
