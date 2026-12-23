"""Randomized: sleeps, wakes, wake-time changes, keys, timers, failed calls and kills at
once, against a fake PC (support.world). A seed replays exactly and is printed on failure;
support.play says which rules are checked.
"""

import pytest
import support.play as play_module
from support.play import play

NAMED_SEEDS = (100, 198, 200, 768, 927)
# 4171: a wake without the lock saved over a killed sleep's lights. 4890: the projector
# was off the list at the wake.
REGRESSION_SEEDS = (4171, 4890)


def _assert_holds(seed: int, tmp_path, monkeypatch) -> None:
    world = play(seed, tmp_path, monkeypatch)
    assert not world.broken, f"seed {seed}: {world.broken}\n" + "\n".join(world.trace[-80:])


@pytest.mark.parametrize("first", range(0, 200, 50))
def test_overlapping_commands_keep_the_rules(tmp_path, monkeypatch, first) -> None:
    for seed in range(first, first + 50):
        if seed not in NAMED_SEEDS:
            _assert_holds(seed, tmp_path, monkeypatch)


@pytest.mark.parametrize("seed", NAMED_SEEDS)
def test_named_seeds_keep_the_rules(tmp_path, monkeypatch, seed) -> None:
    _assert_holds(seed, tmp_path, monkeypatch)


@pytest.mark.parametrize("seed", REGRESSION_SEEDS)
def test_seeds_that_once_broke_a_rule(tmp_path, monkeypatch, seed) -> None:
    _assert_holds(seed, tmp_path, monkeypatch)


def test_the_seed_that_broke_at_higher_rates(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(play_module, "FAILING_RUNS", 1.0)
    monkeypatch.setattr(play_module, "KILLING_RUNS", 1.0)
    _assert_holds(1162, tmp_path, monkeypatch)
