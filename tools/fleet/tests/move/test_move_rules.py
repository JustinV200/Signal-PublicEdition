"""The move order's rules under crashes, lost answers, dead PCs and PCs that wake up late.

After every op: (a) never two identities that open, (b) the new PC is active only once the old
one let go or the owner overrode, (c) the old one lets go only after "ready" for that listing,
(d) no daemon runs once off is proven, (e) the saved switch list never changes, (f) a finished
move turns on what was on there and on the old PC, (g) a new PC is "ready" only while the old
one remembers it has asked. A PC that handed over stays "let go" of jobs. And once the faults
stop, a few commands end with exactly one active install.
"""

import random

import pytest
from support.fake_pcs import World
from support.move_checks import assert_one_active_install
from support.move_world import STAGING, Sim

SEEDS = 1000
MAX_STEPS = 60
MAX_RECOVERY = 5
# Seeds that once failed.
REGRESSIONS: tuple[int, ...] = ()


def kill(sim: Sim, pc) -> None:
    if not (sim.old.dead or sim.new.dead):
        pc.dead = True


def wake(sim: Sim) -> None:
    """The old PC comes back, unless it's gone for good."""
    old = sim.old
    if not old.dead:
        return
    arrival, departure = sim.new.arrival, old.departure
    if sim.sworn_gone is old:
        sim.sworn_gone = None
        # "ready" needs "asked" saved there first, so a PC finished alone can't have cancelled.
        assert departure and departure.migration == arrival.migration and old.away
        assert departure.phase in ("asked", "moved", "finished")
        sim.world.woken = old
    old.dead = False
    sim.restart(old)


def random_command(sim: Sim, rng: random.Random) -> None:
    world, old, new = sim.world, sim.old, sim.new
    world.confirm_handover = rng.random() < 0.85
    world.confirm_changing = rng.random() < 0.5
    pick = rng.random()
    if pick < 0.40:
        sim.run(sim.old_migrate)
    elif pick < 0.50:
        sim.run(sim.new_migrate)
    elif pick < 0.55:
        reachable = rng.random() < 0.7
        sim.run(lambda: sim.old_cancel(reachable))
        if world.woken is old:
            assert old.away and not old.running, "a woken PC cancelled its way back on"
    elif pick < 0.59:
        sim.run(sim.new_cancel)
    elif pick < 0.63 and new.dead:
        sim.run(sim.take_back)
    elif pick < 0.68 and old.dead:
        sim.run(sim.finish_alone)
    elif pick < 0.70:
        kill(sim, old)
    elif pick < 0.71:
        kill(sim, new)
    elif pick < 0.76:
        wake(sim)
    elif pick < 0.82:
        old.version += 1
    elif pick < 0.85:
        new.diverged = not new.diverged
    elif pick < 0.88:
        world.switch_fails = True
    elif pick < 0.89:
        sim.other_old_pc()
    elif pick < 0.93:
        sim.take_claim()
    else:
        sim.move_back()


def recover(sim: Sim, rng: random.Random) -> None:
    """What the owner does once nothing else goes wrong."""
    world = sim.world
    world.faults.rate, sim.link_rate, world.switch_fails = 0.0, 0.0, False
    world.confirm_handover = world.confirm_changing = True
    sim.new.diverged = False
    if rng.random() < 0.6:  # else it stays gone
        wake(sim)
    commands: list = []

    def do(command) -> None:
        commands.append(command)
        assert sim.run(command) is None

    old, new = sim.old, sim.new
    cancel = rng.random() < 0.5
    if old.dead:
        phase = new.arrival.phase if new.arrival else None
        if phase == "receiving":
            do(sim.new_cancel)
        elif phase == "ready":
            do(sim.finish_alone)
        elif phase in ("released", "placed"):
            do(sim.new_migrate)
        if new.away == ("moved", old.name):
            # It had moved to the PC that is gone: `fleet take-back` there.
            do(sim.take_back_moved_away)
    elif new.dead:
        departure = old.departure
        if departure and departure.phase == "sending" and not departure_has_let_go(sim):
            do(lambda: sim.old_cancel(False))
        elif departure:
            do(sim.take_back)
    else:
        if new.arrival and new.arrival.phase in ("released", "placed"):
            do(sim.new_migrate)
        departure = old.departure
        if departure and departure.phase != "finished":
            if cancel and not departure_has_let_go(sim):
                # "past the point of dropping the move" sends the owner to migrate.
                commands.append(sim.old_cancel)
                if sim.run(sim.old_cancel) is not None:
                    do(sim.old_migrate)
                    do(sim.new_migrate)
            else:
                do(sim.old_migrate)
                do(sim.new_migrate)
        # A cancel that didn't reach the new PC (or named a newer move) leaves it staging.
        departure, arrival = old.departure, new.arrival
        if not departure and arrival and arrival.phase in STAGING:
            assert arrival.phase == "receiving", 'a "ready" nobody will release'
            do(sim.new_cancel)
    assert len(commands) <= MAX_RECOVERY


def departure_has_let_go(sim: Sim) -> bool:
    return sim.old.departure.phase == "moved" or sim.old.moved


def play(seed: int) -> None:
    rng = random.Random(seed)
    held = ("trading",) if rng.random() < 0.3 else ()
    sim = Sim(World(has_identity=rng.random() < 0.8, held=held), rng)
    sim.world.faults.rate = rng.choice((0.0, 0.005, 0.02, 0.06))
    sim.link_rate = rng.choice((0.0, 0.02, 0.1))
    for _ in range(rng.randint(1, MAX_STEPS)):
        random_command(sim, rng)
    recover(sim, rng)
    assert_one_active_install(sim)


def test_random_moves_keep_the_rules():
    for seed in (*REGRESSIONS, *range(SEEDS)):
        try:
            play(seed)
        except BaseException as error:
            raise AssertionError(f"seed {seed}: {error!r}") from error


@pytest.mark.parametrize("has_identity", [True, False])
def test_a_clean_move_survives_a_crash_at_every_op(has_identity):
    clean = Sim(World(has_identity=has_identity))
    clean.run(clean.old_migrate)
    clean.run(clean.new_migrate)
    assert clean.new.arrival.phase == "done" and clean.old.departure.phase == "finished"
    for name, ops in clean.world.faults.counts.items():
        for number in range(1, ops + 1):
            sim = Sim(World(has_identity=has_identity))
            sim.world.faults.crash_at = (name, number)
            sim.run(sim.old_migrate)
            sim.run(sim.new_migrate)
            sim.world.faults.crash_at = None
            sim.run(sim.old_migrate)
            sim.run(sim.new_migrate)
            assert sim.new.arrival.phase == "done", f"crash at {name} op {number}"
            assert_one_active_install(sim)
