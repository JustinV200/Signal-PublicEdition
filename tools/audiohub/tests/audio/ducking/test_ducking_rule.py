"""Randomized test of the ducking rule against a fake sound server.

The rule: after speech ends, every open stream has its own original or the
level the user set. Each seed is a random sequence of speech starting and
ending, user changes, streams opening and closing, listings failing and hub
restarts, including in the middle of a fade.

Left out, as the accepted limits: the user setting one stream below the ducked
level (more than five times quieter than the app's loudest); the user changing
a volume while an entry is still marked `fading` (a fade was cut short); a user
level too close to a ducked one to tell apart; and, after the user changed the
app's volume during speech, whether a stream opened since ends at that level or
the one before (both pass).
"""

import contextlib
import json
import logging
import random
from pathlib import Path

import pytest

from audiohub.audio import Ducker
from audiohub.config import DuckingSettings

from .conftest import FakeSoundServer, HubDied, die

STEPS = 30
# (seed, steps) that once failed: 7 lost a user's level, 459 missed a stream
# opened during recovery.
FAILED_ONCE = [(7, 30), (459, 45)]
SEQUENCES = [(seed, STEPS) for seed in range(100)] + FAILED_ONCE
DUCK_LEVEL = 0.2
MAX_STREAMS = 3


class Run:
    """One seeded sequence, and what each open stream should end up at."""

    def __init__(self, seed: int, server: FakeSoundServer, state_path: Path) -> None:
        self.random = random.Random(seed)
        self.server, self.state_path = server, state_path
        # Stream id -> its level by right; None for one born while ducking, which
        # may end at any level that was ever a real one.
        self.want: dict[str, float | None] = {}
        self.real = {server.stored}
        self.log: list[str] = []
        self.has_avoided_quiet = False
        self.ducker = self.start_hub()
        self.open_stream()

    def start_hub(self) -> Ducker:
        settings = DuckingSettings(level=DUCK_LEVEL, fade_ms=50)
        while True:  # the armed death can hit the recovery at start-up too
            with contextlib.suppress(HubDied):
                return Ducker(settings, state_path=self.state_path)

    def state(self) -> dict:
        return json.loads(self.state_path.read_text()) if self.state_path.exists() else {}

    def open_stream(self) -> None:
        stream_id = self.server.open()
        is_holding = bool(self.state())
        self.want[stream_id] = None if is_holding else self.server.stored
        if not is_holding:
            self.real.add(self.server.stored)

    def change_by_user(self) -> None:
        if not self.server.streams or any(e.get("fading") for e in self.state().values()):
            return
        stream_id = self.random.choice(sorted(self.server.streams))
        level = round(self.random.uniform(0.05, 1.0), 3)
        # A level this close to a ducked one can't be told from it.
        if any(abs(level - entry["ducked"]) < 0.02 for entry in self.state().values()):
            return
        if self.makes_a_quiet_stream(stream_id, level):
            self.has_avoided_quiet = True
            return
        self.server.set_by_user(stream_id, level)
        self.want[stream_id] = level
        self.real.add(level)

    def makes_a_quiet_stream(self, stream_id: str, level: float) -> bool:
        """Whether this change would leave one stream under another's ducked level."""
        others = [s for s in self.server.streams if s != stream_id]
        levels = [level, *(self.want[s] for s in others if self.want[s] is not None)]
        return min(levels) < DUCK_LEVEL * max(levels)

    def arm_something(self) -> None:
        def close_one(server: FakeSoundServer) -> None:
            if server.streams:
                server.close(self.random.choice(sorted(server.streams)))

        def open_one(server: FakeSoundServer) -> None:
            if len(server.streams) < MAX_STREAMS:
                self.want[server.open()] = None

        action = self.random.choice([die, close_one, open_one])
        self.log.append(f"arm {action.__name__}")
        if self.random.random() < 0.25:
            self.server.fail_listing(self.random.randint(0, 2))
        else:
            self.server.arm(self.random.randint(0, 7), action)

    def step(self) -> None:
        choice = self.random.choices(
            ["duck", "restore", "user", "open", "close", "restart", "arm"],
            [5, 5, 4, 2, 2, 1, 3],
        )[0]
        self.log.append(f"{choice} {self.server.streams}")
        if choice == "arm":
            self.arm_something()
        elif choice == "user":
            self.change_by_user()
        elif choice == "open" and len(self.server.streams) < MAX_STREAMS:
            self.open_stream()
        elif choice == "close" and self.server.streams:
            self.server.close(self.random.choice(sorted(self.server.streams)))
        elif choice == "restart":
            self.ducker = self.start_hub()
        elif choice in ("duck", "restore"):
            try:
                getattr(self.ducker, choice)()
            except HubDied:
                self.ducker = self.start_hub()

    def check(self) -> None:
        """With nothing held, every stream must be where it belongs."""
        if self.state():
            return
        for stream_id, level in self.server.streams.items():
            want = self.want[stream_id]
            if want is None:
                assert any(level == pytest.approx(real) for real in self.real), stream_id
                self.want[stream_id] = level
            else:
                assert level == pytest.approx(want), stream_id

    def finish(self) -> None:
        """Speech that runs to its end must leave nothing held and every stream right."""
        self.server.disarm()
        if not self.server.streams:
            self.open_stream()
        for _ in range(3):
            self.ducker.duck()
            self.ducker.restore()
        assert not self.state(), "an entry was never resolved"
        self.check()
        # Nothing is stuck unducked: a fresh speech turns every stream down.
        loudest = max(self.server.streams.values())
        self.ducker.duck()
        assert list(self.server.streams.values()) == pytest.approx(
            [loudest * DUCK_LEVEL] * len(self.server.streams)
        )
        self.ducker.restore()
        self.check()


def test_every_stream_ends_at_its_own_or_the_users_level(sound_server, tmp_path, caplog):
    caplog.set_level(logging.CRITICAL)  # the injected failures are expected
    for seed, steps in SEQUENCES:
        sound_server.__init__()
        run = Run(seed, sound_server, tmp_path / f"{seed}-{steps}.json")
        try:
            for _ in range(steps):
                run.step()
                run.check()
            run.finish()
        except AssertionError:
            print(f"failing seed: {seed}", *run.log, sep="\n")
            raise
