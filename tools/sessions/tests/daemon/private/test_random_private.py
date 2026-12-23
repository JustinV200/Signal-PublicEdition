"""Seeded random histories: whatever anyone does, a private job's words stay where they are.

A cloud and a local fake agent sit behind the real router. Each history starts a private job
and an ordinary manager, then runs random ops from the daemon's registry, as the owner and as
agents, with auto-close and restarts among them.
"""

import json
import logging
import random
from pathlib import Path

import pytest
from daemon.conftest import DaemonHarness
from support.fakes import FakeAdapter
from support.private_jobs import CANARY, job_args

from claude_sessions.agents import RoutingAdapter
from claude_sessions.daemon.auto_close import AutoCloser
from claude_sessions.daemon.background.private_waiting import check
from claude_sessions.ipc import op_registry
from claude_sessions.models import Source

pytestmark = pytest.mark.asyncio

HISTORIES = 300
STEPS = 6
HISTORIES_PER_DAEMON = 25
# Ops that would end the daemon, open a window, or never answer; rooms make their own agents.
_SKIPPED = ("shutdown", "subscribe", "owner_start", "owner_start_result", "private_start")
_WORDS = {
    "prompt": "carry on",
    "name": "helper",
    "model": "sonnet",
    "mode": "default",
    "permission_mode": "default",
    "current_task": "tidying",
    "next_step": "more",
    "client": "other",
    "kind": "read",
}


class _World:
    """One daemon with its two fake agents."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.cloud, self.local = FakeAdapter(), FakeAdapter()
        router = RoutingAdapter({Source.CLAUDE: self.cloud, Source.LOCAL: self.local})
        self.daemon = DaemonHarness(folder / ".state", folder, router)
        self.logged: list[list[str]] = []

    async def auto_close(self) -> None:
        async def waits() -> dict:
            return {}

        async def brief(argv: list[str]) -> None:
            self.logged.append(argv)

        now = [0.0]
        closer = AutoCloser(self.daemon.manager, lambda: now[0], waits, brief)
        await closer.tick(1.0)
        now[0] = 10.0
        await closer.tick(1.0)


def _args(rng: random.Random, op, ids: list[str]) -> dict:
    """Arguments for any registered op; a wrong one is refused, which is fine too."""
    args = {}
    for spec in op.args:
        if not spec.is_required and spec.name != "sender" and rng.random() < 0.7:
            continue
        if spec.name in ("id", "session", "agent", "agent_id"):
            args[spec.name] = rng.choice(ids)
        elif spec.name == "sender":
            args[spec.name] = rng.choice([*ids, "main"])
        elif spec.kind is bool:
            args[spec.name] = rng.random() < 0.5
        elif spec.kind in (int, float):
            args[spec.name] = rng.randrange(1, 50)
        elif spec.name in _WORDS:
            args[spec.name] = _WORDS[spec.name]
    return args


async def _history(world: _World, seed: int, caplog: pytest.LogCaptureFixture) -> None:
    rng, daemon = random.Random(seed), world.daemon
    job = await daemon.call("private_start", **job_args(world.folder))
    other = await daemon.call("create_manager", repo=str(world.folder), prompt="hello")
    ids = [job["id"], other["id"], job["claude_session_id"]]
    ops = op_registry()
    names = sorted(name for name in ops if name not in _SKIPPED and not name.startswith("room"))
    owner_removed = False
    for _ in range(STEPS):
        roll = rng.random()
        if roll < 0.08:
            await world.auto_close()
        elif roll < 0.12:
            await daemon.crash_and_restart()
        elif roll < 0.16:
            await check(daemon.manager)
        else:
            op = ops[rng.choice(names)]
            args = _args(rng, op, ids)
            try:
                reply = await daemon.call(op.name, **args)
            except Exception as error:  # A refusal is an answer too, and must say nothing.
                reply = str(error)
            else:
                if op.name == "remove_agent" and args["id"] == job["id"]:
                    owner_removed = "sender" not in args
                    assert owner_removed, "an agent removed a private job"
            if "sender" in args:
                assert CANARY not in json.dumps(reply, default=str), (op.name, args)
    kept = [s.record for s in daemon.manager.all_sessions() if s.record.id == job["id"]]
    assert owner_removed or (kept and kept[0].is_private), "a private job was lost"
    for record in [s.record for s in daemon.manager.all_sessions()]:
        await daemon.manager.remove(record.id)
    _nothing_leaked(world, caplog)


def _nothing_leaked(world: _World, caplog: pytest.LogCaptureFixture) -> None:
    daemon = world.daemon
    for session in world.cloud.sessions:
        assert session.spec.private is None and CANARY not in str(session.prompts)
    for session in world.local.sessions:
        assert session.spec.private is not None
    assert CANARY not in str([(note.source, note.text) for note in daemon.hub.notes])
    assert CANARY not in str(world.logged)
    assert CANARY not in caplog.text
    if daemon.records_file.exists():
        assert CANARY not in daemon.records_file.read_text(encoding="utf-8")


async def test_random_private(server, tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.INFO, logger="claude_sessions")
    for first in range(0, HISTORIES, HISTORIES_PER_DAEMON):
        folder = tmp_path / str(first)
        folder.mkdir()
        world = _World(folder)
        await world.daemon.start()
        try:
            for seed in range(first, first + HISTORIES_PER_DAEMON):
                caplog.clear()
                try:
                    await _history(world, seed, caplog)
                except Exception as error:
                    raise AssertionError(f"seed {seed} failed: {error!r}") from error
        finally:
            await world.daemon.close()
