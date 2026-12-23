"""Room runs' rules over random histories: starts, stops, restarts, failures and time.

The real RoomRuns on fake agents and a fake clock, without threads, so a seed replays
exactly. After every step it checks: one launch per id at most, none after a stop, `stopped`
only once nothing is alive, no lane limit passed, nothing alive 10 s past its time, and a
finished run reads the same ever after.
"""

import logging
import random
from pathlib import Path

import pytest
from support.runs import ROOMS, RunWorld, run_id, spec

from claude_sessions.daemon.rooms import LANES
from claude_sessions.daemon.rooms.run_spec import FULL, MAX_PAUSED_S, PAUSED
from claude_sessions.daemon.session import SessionError

SEEDS = range(200)
# Every seed that once failed stays here.
REGRESSION_SEEDS: tuple[int, ...] = ()
STEPS = 40
RUNS_PER_SEED = 14
FINISHED = ("done", "failed", "stopped")
GRACE_S = 10
SWEEP_S = 5


class Checker:
    """One seed's history, with what the rules need to remember."""

    def __init__(self, world: RunWorld, rng: random.Random) -> None:
        self.world, self.rng = world, rng
        self.specs = {}
        for number in range(RUNS_PER_SEED):
            run = run_id(number)
            lane, room = rng.choice(list(LANES)), rng.choice(ROOMS[: rng.choice((1, 3))])
            self.specs[run] = spec(run, lane, room, max_s=rng.choice((60, 300)))
        self.launches: list[str] = []
        self.stopped: set[str] = set()
        self.reserved_at: dict[str, float] = {}
        self.paused: dict[str, float] = {}
        self.outcomes: dict[str, dict] = {}
        self.started: set[str] = set()
        self.is_shaken = False
        world.adapter.on_open = self._on_open

    def _on_open(self, launch_spec) -> None:
        run = launch_spec.agent_id
        assert run not in self.launches, "an id launched twice"
        assert run not in self.stopped, "launched after a stop"
        self.launches.append(run)

    def start(self) -> None:
        run = self.rng.choice(list(self.specs))
        is_new = run not in self.world.runs._live
        self.started.add(run)
        answer = self.world.runs.start(self.specs[run])
        if is_new and answer["state"] == "working" and run not in self.launches:
            self.reserved_at[run] = self.world.now

    async def stop(self) -> None:
        run = self.rng.choice(list(self.specs))
        try:
            await self.world.runs.stop(self.specs[run].policy.room, run)
        except SessionError:
            return  # The kill wasn't confirmed; it was launched, so it can't launch again.
        self.stopped.add(run)
        self.started.add(run)
        self.is_shaken = True

    async def pass_time(self) -> None:
        """Advance the clock as the sweeper sees it, counting time spent asking."""
        for _ in range(self.rng.choice((1, 1, 2, 12, 40))):
            self.world.now += SWEEP_S
            for run in self.world.questions.waiting:
                self.paused[run] = self.paused.get(run, 0) + SWEEP_S
            await self.world.runs.sweep()
            await self.world.settle()
            self.check()

    async def step(self) -> None:
        world, rng = self.world, self.rng
        live = [s for s in world.adapter.sessions if s.is_alive]
        action = rng.choice(
            ["start"] * 6
            + ["stop"] * 2
            + ["finish", "finish", "ask", "answer", "time", "time", "hold", "release"]
            + ["pause", "launch_error", "kill_error", "restart"]
        )
        if action == "start":
            self.start()
        elif action == "stop":
            await self.stop()
        elif action == "time":
            await self.pass_time()
        elif action == "finish" and live:
            session = rng.choice(live)
            if rng.random() < 0.3:
                session.fail()
            else:
                session.finish(rng.choice(("fine", "x" * 300_000)))
        elif action == "ask" and live:
            rng.choice(live).start_asking()
        elif action == "answer" and world.questions.waiting:
            world.questions.answer(rng.choice(list(world.questions.waiting)))
        elif action == "hold":
            world.check.is_held = True
        elif action == "release":
            world.check.is_held = False
            world.check.release()
        elif action == "pause":
            world.check.pause_words = None if world.check.pause_words else "Usage guard: busy"
        elif action == "launch_error":
            world.adapter.launch_errors = 1
        elif action == "kill_error" and live:
            # Once through ManagedSession.stop, once or twice more through the proof close.
            rng.choice(live).close_failures = rng.choice((1, 2))
        elif action == "restart":
            await world.restart()
            self.paused.clear()
            self.is_shaken = True
        await world.settle()
        # A held usage check answers within its own 25 s.
        if world.check.waiting and rng.random() < 0.5:
            world.check.release()
            await world.settle()

    def check(self) -> None:
        world = self.world
        alive = world.alive()
        for lane_name, lane in LANES.items():
            rooms = [self.specs[r].policy.room for r in alive if self.specs[r].lane == lane_name]
            assert len(rooms) <= lane.max_live, f"lane {lane_name} over its limit"
            if lane.max_per_room:
                assert all(rooms.count(room) <= lane.max_per_room for room in rooms)
        for run in alive:
            paused = min(self.paused.get(run, 0), MAX_PAUSED_S)
            late = self.reserved_at[run] + self.specs[run].max_s + paused + GRACE_S
            assert world.now <= late, f"run {run[-2:]} is alive past its time"
        for run in self.started:
            # A finished run is read again only after what could change it.
            if run in self.outcomes and not self.is_shaken:
                continue
            seen = world.runs.result(self.specs[run].policy.room, run)
            if seen["state"] == "stopped":
                assert run not in alive, "stopped with something alive"
            if run in self.outcomes:
                assert seen == self.outcomes[run], "a finished run changed"
            elif seen["state"] in FINISHED:
                self.outcomes[run] = seen
                assert len(seen["text"].encode()) <= 100_000
            assert seen["state"] not in (FULL, PAUSED) or run not in self.launches
        self.is_shaken = False


class MemoryRunStore:
    """RunStore kept in memory (test_runs.py covers the files): disk would take most of the
    time. Restarts see the same records, as they would on disk."""

    def __init__(self, records: dict) -> None:
        self.records = records

    def read(self, run: str) -> dict | None:
        return dict(self.records[run]) if run in self.records else None

    def write(self, run: str, record: dict) -> None:
        self.records[run] = dict(record)

    def ids(self) -> list[str]:
        return list(self.records)


async def _play(seed: int, folder: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(folder))
    records: dict = {}
    monkeypatch.setattr(
        "claude_sessions.daemon.rooms.runs.RunStore", lambda _: MemoryRunStore(records)
    )
    world = RunWorld(folder)
    checker = Checker(world, random.Random(seed))
    for _ in range(STEPS):
        await checker.step()
        checker.check()
    # At the end, time alone clears everything that is left.
    world.check.is_held, world.check.pause_words = False, None
    world.check.release()
    for session in world.adapter.sessions:
        session.close_failures = 0
    world.now += 1800 + MAX_PAUSED_S
    for _ in range(3):
        await world.runs.sweep()
        await world.settle()
    assert world.alive() == [] and world.runs._live == {}
    await world.restart()


@pytest.mark.asyncio
async def test_rules_hold_over_random_histories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.CRITICAL)  # The failures are on purpose; formatting them is slow.
    for seed in (*REGRESSION_SEEDS, *SEEDS):
        try:
            await _play(seed, tmp_path / str(seed), monkeypatch)
        except Exception as error:
            raise AssertionError(f"seed {seed} failed: {error!r}") from error
