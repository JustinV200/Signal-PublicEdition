"""What each side refuses (plan section 5): wrong order, wrong PC, too late, a wrong oath.

The randomized test can't see most of these: a correct old PC never asks for them.
"""

import platform
from dataclasses import replace

import pytest
from support.fake_ops import OldOps
from support.fake_pcs import World
from support.move_world import Sim

from signal_fleet.move import OATH, Oath, OldInfo, finish_alone, take_back

OTHER = OldInfo("gamma", "gamma", "linux", "head")


def at(phase: str) -> Sim:
    """A move stopped with the old PC in "phase"."""
    sim = Sim(World())
    sim.world.confirm_handover = phase == "moved"
    sim.run(sim.old_migrate)
    if phase == "sending":  # as if it had stopped before the question
        sim.old.departure = replace(sim.old.departure, phase="sending")
        sim.new.arrival = replace(sim.new.arrival, phase="receiving", digest=None)
    return sim


def migration(sim: Sim) -> str:
    return sim.old.departure.migration


CASES = [
    ("sending", "another PC", lambda s: s.arriving(s.new).start("x", OTHER, True, ())),
    ("moved", "a new move over an unfinished one", lambda s: s.arriving(s.new).start(
        "x", OTHER, True, ())),
    ("sending", "release of another move", lambda s: s.arriving(s.new).release("x")),
    ("asked", "new cancel when ready", lambda s: s.new_cancel()),
    ("sending", "take back before the question", lambda s: take_back(
        OldOps(s.world, s.old), Oath("beta", OATH))),
    ("asked", "cancel unheard once asked", lambda s: s.old_cancel(reachable=False)),
    ("asked", "take back, wrong sentence", lambda s: take_back(
        OldOps(s.world, s.old), Oath("beta", "yes"))),
    ("asked", "finish alone, wrong name", lambda s: finish_alone(
        s.arriving(s.new), Oath("beta", OATH))),
    ("moved", "cancel after the handover", lambda s: s.old_cancel()),
]  # fmt: skip


@pytest.mark.parametrize(("phase", "what", "command"), CASES, ids=[c[1] for c in CASES])
def test_wrong_role_is_refused(phase, what, command):
    sim = at(phase)
    before = (sim.old.departure, sim.new.arrival, sim.old.identity, sim.old.enabled.copy())
    assert sim.run(lambda: command(sim)) is not None
    assert (sim.old.departure, sim.new.arrival, sim.old.identity, sim.old.enabled) == before


def test_release_before_ready_is_refused():
    sim = Sim(World())
    sim.run(lambda: sim.arriving(sim.new).start("m", OTHER, True, ()))
    assert sim.run(lambda: sim.arriving(sim.new).release("m")) is not None
    assert sim.new.arrival.phase == "receiving"
    assert sim.run(lambda: finish_alone(sim.arriving(sim.new), Oath("gamma", OATH)))


def test_a_pc_with_an_identity_takes_only_the_move_it_holds():
    sim = Sim(World())
    sim.run(sim.old_migrate)
    sim.run(sim.new_migrate)
    held = sim.new.arrival.migration
    said = sim.run(lambda: sim.arriving(sim.new).start("another", OTHER, True, ()))
    assert said.startswith(f"{platform.node()} has its own rooms identity")
    assert sim.arriving(sim.new).start(held, OTHER, True, ()) == "done"


@pytest.mark.parametrize(
    ("phase", "words"),
    [
        ("ready", "Only alpha can drop this now"),
        ("released", "run `fleet migrate --new` to finish"),
        ("placed", "run `fleet migrate --new` to finish"),
        ("done", "the move is finished"),
    ],
)
def test_the_new_pc_says_why_it_cannot_cancel(phase, words):
    sim = at("asked")
    sim.new.arrival = replace(sim.new.arrival, phase=phase)
    assert words in sim.run(sim.new_cancel)
