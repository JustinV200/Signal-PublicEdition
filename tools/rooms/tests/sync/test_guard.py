"""PeerGuard: rate limit, throttle, block by identity, and honest traffic never offends."""

from signal_rooms.sync.guard import (
    BLOCK_S,
    BURST,
    OFFENSES_TO_THROTTLE,
    RATE_PER_S,
    THROTTLE_S,
    PeerGuard,
)

KEY = "ab" * 32


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_rate_then_throttle_then_block():
    clock = Clock()
    guard = PeerGuard(clock)
    assert all(guard.admit_request(KEY) is None for _ in range(int(BURST)))
    assert guard.admit_request(KEY) == "slow down"  # over the rate: an offense
    for _ in range(3 * OFFENSES_TO_THROTTLE):  # offenses make a throttle, then a block
        guard.offense(KEY)
        if guard.admit_request(KEY) == "throttled":
            clock.now += THROTTLE_S + 1  # wait it out; the next burst of offenses throttles again
    assert guard.is_blocked(KEY) and guard.blocked() == [KEY]
    assert guard.admit_request(KEY) == "blocked"
    assert not guard.is_blocked("someone else")
    clock.now += BLOCK_S + 1
    assert guard.admit_request(KEY) is None and guard.blocked() == []


def test_throttle_expires_and_honest_rate_passes():
    clock = Clock()
    guard = PeerGuard(clock)
    for _ in range(OFFENSES_TO_THROTTLE):
        guard.offense(KEY)
    assert guard.admit_request(KEY) == "throttled"
    clock.now += THROTTLE_S + 1
    assert guard.admit_request(KEY) is None
    # a full pull cycle's worth of requests, spread at the allowed rate, never offends
    for _ in range(500):
        clock.now += 1 / RATE_PER_S
        assert guard.admit_request(KEY) is None
    assert not guard.is_blocked(KEY)
