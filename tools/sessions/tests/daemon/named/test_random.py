"""What must always hold for named managers, over random actions from fixed seeds: one agent and
one process each, started only with the words the settings have at that moment, never moved to
another source by themselves, every accepted message delivered once, and nothing Signal had on
its way for one chat reaching the next.

support.named_sequence plays a seed; time is virtual (support.switch_runtime), so it replays.
"""

import asyncio
import logging
from collections import Counter
from pathlib import Path

import pytest
from support.named_sequence import NamedSequence
from support.switch_runtime import VirtualLoop
from support.switching import turn_local_on

SEEDS = range(300)
# A crash cancels calls that never got to start.
pytestmark = pytest.mark.filterwarnings("ignore:coroutine .* was never awaited")


@pytest.fixture(autouse=True)
def _simulated(monkeypatch, model_settings: Path) -> None:
    turn_local_on(model_settings, monkeypatch)
    logging.getLogger("claude_sessions").setLevel(logging.CRITICAL)

    async def inline(func, /, *args, **kwargs):
        await asyncio.sleep(0)
        return func(*args, **kwargs)

    monkeypatch.setattr(asyncio, "to_thread", inline)
    yield
    logging.getLogger("claude_sessions").setLevel(logging.NOTSET)


def test_random_named_managers(tmp_path: Path, setups_file: Path) -> None:
    met: Counter[str] = Counter()
    failed = {}
    for seed in SEEDS:
        with asyncio.Runner(loop_factory=VirtualLoop) as runner:
            sequence = NamedSequence(seed, tmp_path / str(seed), setups_file)
            runner.run(sequence.go())
        met += sequence.met
        if sequence.violations:
            failed[seed] = sequence.violations
    assert failed == {}
    # The seeds reach what they are for.
    assert all(
        met[what] > 50 for what in ("delivered", "refused", "switched", "new_chat", "told")
    ), met
