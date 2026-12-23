"""This PC's relayed data this month, and whether the monthly allowance is used up.

Part of member_relay/. The sidecar counts bytes from 0 each time it starts; this adds up the
growth and keeps it in `<state_dir>/member_relay_usage.json` by calendar month (UTC).
"""

import json
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from signal_rooms.checks import is_int
from signal_rooms.owner_only import write_json_atomic

logger = logging.getLogger(__name__)

USAGE_FILE = "member_relay_usage.json"
USAGE_VERSION = 1
MONTHLY_BYTES = 20_000_000_000  # all rooms together, in plus out
READ_EVERY_S = 10.0
SPENT_WORDS = "this month's relay data is used up"


class RelayUsage:
    """This PC's relayed bytes this month, for all rooms together. Not thread-safe."""

    def __init__(self, state_dir: Path, clock: Callable[[], float] = time.time) -> None:
        """Load the count from `state_dir`; `clock` is wall time, which names the month."""
        self._path = state_dir / USAGE_FILE
        self._clock = clock
        self._month, self._bytes = self._load()
        self._last = 0  # the sidecar's total at the last read
        self._next_read = float("-inf")
        self._save_failed = False

    def new_link(self) -> None:
        """A new sidecar counts from 0."""
        self._last = 0

    def due(self, monotonic: float) -> bool:
        """True at most every READ_EVERY_S: time to ask the sidecar again."""
        if monotonic < self._next_read:
            return False
        self._next_read = monotonic + READ_EVERY_S
        return True

    def add(self, total: int) -> None:
        """Add the growth of the sidecar's `total` since the last one, and save.

        A save that fails is logged once; the count goes on in memory.
        """
        # A lower total means the count started again, so all of it is new.
        growth = total - self._last if total >= self._last else total
        self._last = total
        month = self._month_now()
        used = growth + (self._bytes if month == self._month else 0)
        if (month, used) == (self._month, self._bytes):
            return
        self._month, self._bytes = month, used
        self._save()

    @property
    def is_spent(self) -> bool:
        """Whether this month's allowance is used up; False again in a new month."""
        return self._month == self._month_now() and self._bytes >= MONTHLY_BYTES

    def _month_now(self) -> str:
        return datetime.fromtimestamp(self._clock(), UTC).strftime("%Y-%m")

    def _load(self) -> tuple[str, int]:
        """`(month, bytes)` as stored; zero for a missing or damaged file."""
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            if data["v"] != USAGE_VERSION or not isinstance(data["month"], str):
                raise ValueError("wrong shape or version")
            if not is_int(data["bytes"]):
                raise ValueError("bad byte count")
            return data["month"], data["bytes"]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError, TypeError) as error:
            # Losing a count harms nobody; the next save overwrites the file.
            logger.warning("member relay: counting from zero, bad %s: %s", USAGE_FILE, error)
        return self._month_now(), 0

    def _save(self) -> None:
        data = {"v": USAGE_VERSION, "month": self._month, "bytes": self._bytes}
        try:
            # Not owner-only: just a month and a count, and icacls would run at every save.
            write_json_atomic(self._path, data, owner_only=False)
        except OSError as error:
            if not self._save_failed:
                self._save_failed = True
                logger.warning("member relay: can't save the data count: %s", error)
