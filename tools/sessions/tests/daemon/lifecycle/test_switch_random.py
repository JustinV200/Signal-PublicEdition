"""Random actions against agents that misbehave while one is moved between sources: what
must always hold, from 500 fixed seeds.

The sequences are support.switch_sequence, the checks support.switch_invariants. Time is
virtual, so a seed replays exactly and the 10-minute limits cost nothing: the loop jumps to
the next timer whenever nothing is ready, and threads run inline.
"""

import asyncio
import logging
import random
from pathlib import Path

import pytest
from support.switch_runtime import VirtualLoop
from support.switch_sequence import MET, MUST_MEET, Sequence
from support.switching import turn_local_on

from claude_sessions.daemon.context import handoff
from claude_sessions.daemon.session import reader
from claude_sessions.daemon.tree import REGISTRY

SEEDS = range(500)
# Sequences that once failed stay here, run first.
FIXED_SEEDS: tuple[int, ...] = ()


# A crash cancels calls that never got to start.
pytestmark = pytest.mark.filterwarnings("ignore:coroutine .* was never awaited")


@pytest.fixture(autouse=True)
def _simulated(monkeypatch, model_settings: Path, tmp_path: Path) -> None:
    turn_local_on(model_settings, monkeypatch)
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(tmp_path / "state"))
    logging.getLogger("claude_sessions").setLevel(logging.CRITICAL)

    async def inline(func, /, *args, **kwargs):
        await asyncio.sleep(0)
        return func(*args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", inline)
    yield
    logging.getLogger("claude_sessions").setLevel(logging.NOTSET)


def test_random_switches(tmp_path: Path, monkeypatch) -> None:
    write_doc, fail = handoff._write_doc, reader.SessionReader._fail
    failed_seeds = []
    reached = {"moved": 0, "back": 0}
    for seed in (*FIXED_SEEDS, *SEEDS):
        with asyncio.Runner(loop_factory=VirtualLoop) as runner:
            sequence = Sequence(seed, tmp_path / str(seed))
            world = sequence.world
            disk = random.Random(seed)

            def full_disk(path, doc, world_disk=disk) -> None:
                if world_disk.random() < 0.05:
                    raise OSError("no space")
                write_doc(path, doc)

            def checked_fail(session, detail, world=world) -> None:
                process = session._agent
                is_silent_new = getattr(process, "is_switch", False) and not process.has_answered
                # A held switch keeps the failure to itself; without one it is a failed session.
                if is_silent_new and not (session.hold and session.hold.has_let_go):
                    world.violations.append("a new model that never answered set error")
                fail(session, detail)

            monkeypatch.setattr(handoff, "_write_doc", full_disk)
            monkeypatch.setattr(reader.SessionReader, "_fail", checked_fail)
            monkeypatch.setattr(
                REGISTRY, "_clock", lambda: 1_800_000_000 + runner.get_loop().time()
            )
            REGISTRY.reload()
            try:
                runner.run(sequence.go())
            except Exception as error:
                failed_seeds.append(seed)
                print(f"seed {seed} failed: {str(error)[:300]}\n  actions: {sequence.history}")
                if len(failed_seeds) >= 5:
                    break
            reached["moved"] += bool(world.switched & world.answered)
            reached["back"] += any(p.startswith("Signal tried") for p in world.prompts)
    assert not failed_seeds, f"failing seeds: {failed_seeds}"
    # The sequences must reach both ends of a switch, or they prove nothing.
    assert reached["moved"] > 70 and reached["back"] > 60, reached
    for name in MUST_MEET:
        for phase in ("writing_notes", "starting", "returning"):
            assert (name, phase) in MET, f"{name} never met a switch that was {phase}"
