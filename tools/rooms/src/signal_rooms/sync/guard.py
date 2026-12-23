"""PeerGuard: a rate limit per peer, then a throttle, then a block for repeat offenders.

Part of sync/. A peer is its identity key when we know it, else "node:<node id>". A token bucket
caps how fast it may ask; going over the rate, or sending a frame we refuse, is an offense. Ten
offenses in a minute earn a minute's throttle (everything refused without parsing, nothing
counted); a third throttle within an hour blocks the peer for a day.

shortcut: blocks live in memory and are forgotten when the daemon restarts; persist them under
the state folder if abuse shows up.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

RATE_PER_S = 20.0
BURST = 60.0
OFFENSE_WINDOW_S = 60.0
OFFENSES_TO_THROTTLE = 10
THROTTLE_S = 60.0
THROTTLES_TO_BLOCK = 3
BLOCK_WINDOW_S = 3600.0
BLOCK_S = 86400.0
MAX_TRACKED = 4096  # peers remembered at once; quiet ones are forgotten past this


def who_of(node: str, key: str | None) -> str:
    """The guard's name for a peer: its identity key if known, else `node:<node id>`."""
    return key if key else f"node:{node}"


@dataclass
class _Record:
    """What the guard remembers about one peer."""

    tokens: float = BURST
    seen_at: float = 0.0
    offenses: list[float] = field(default_factory=list)
    throttles: list[float] = field(default_factory=list)
    throttled_until: float = 0.0
    blocked_until: float = 0.0


class PeerGuard:
    """Thread-safe; `clock` is injectable so tests need no sleeping."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        self._records: dict[str, _Record] = {}

    def _record(self, who: str, now: float) -> _Record:
        if who not in self._records:
            if len(self._records) >= MAX_TRACKED:
                self._records = {w: r for w, r in self._records.items() if self._is_marked(r, now)}
            self._records[who] = _Record(seen_at=now)
        return self._records[who]

    @staticmethod
    def _is_marked(record: _Record, now: float) -> bool:
        """Whether a record still matters: it has offenses, or a live throttle or block."""
        return bool(record.offenses) or now < max(record.throttled_until, record.blocked_until)

    def admit_request(self, who: str) -> str | None:
        """None to go on, else the words to refuse with ("blocked", "throttled", "slow down")."""
        with self._lock:
            now = self._clock()
            record = self._record(who, now)
            if now < record.blocked_until:
                return "blocked"
            if now < record.throttled_until:
                return "throttled"
            record.tokens = min(BURST, record.tokens + (now - record.seen_at) * RATE_PER_S)
            record.seen_at = now
            if record.tokens >= 1:
                record.tokens -= 1
                return None
            self._offend(record, now)
            return "slow down"

    def offense(self, who: str) -> None:
        """Count one offense (a refused or malformed frame, a bad reply)."""
        with self._lock:
            now = self._clock()
            self._offend(self._record(who, now), now)

    def _offend(self, record: _Record, now: float) -> None:
        """Add an offense; maybe start a throttle, maybe a block. Callers hold the lock."""
        if now < record.blocked_until or now < record.throttled_until:
            return
        record.offenses = [t for t in record.offenses if now - t < OFFENSE_WINDOW_S] + [now]
        if len(record.offenses) < OFFENSES_TO_THROTTLE:
            return
        record.offenses = []
        record.throttled_until = now + THROTTLE_S
        record.throttles = [t for t in record.throttles if now - t < BLOCK_WINDOW_S] + [now]
        if len(record.throttles) >= THROTTLES_TO_BLOCK:
            record.blocked_until = now + BLOCK_S

    def is_blocked(self, who: str) -> bool:
        """Whether `who` is blocked right now."""
        with self._lock:
            record = self._records.get(who)
            return record is not None and self._clock() < record.blocked_until

    def blocked(self) -> list[str]:
        """Everyone blocked right now, sorted."""
        with self._lock:
            now = self._clock()
            return sorted(w for w, r in self._records.items() if now < r.blocked_until)
