"""What the move tests assert at the end, and the state most of them start from."""

from support.fake_pcs import World
from support.move_world import Sim


def assert_one_active_install(sim: Sim) -> None:
    world, old, new = sim.world, sim.old, sim.new
    alive = [pc for pc in (old, new) if not pc.dead]
    for pc in alive:
        if pc.away and pc.away[0] == "moved":
            assert not pc.enabled and not pc.identity
        else:
            assert pc.away is None, f"{pc.name} is left {pc.away}"
            assert pc.enabled == pc.truth and pc.running == pc.enabled, f"{pc.name} switches"
    active = [pc for pc in alive if pc.away is None]
    if world.has_identity:
        holders = [pc for pc in active if pc.identity]
        stuck_on_a_dead_pc = any(pc.dead and pc.identity for pc in (old, new))
        assert len(holders) == 1 or (not holders and stuck_on_a_dead_pc and active)
    else:
        assert active


def moved_to_the_question() -> Sim:
    """Everything is on the new PC and the owner said no to the handover."""
    sim = Sim(World())
    sim.world.confirm_handover = False
    sim.run(sim.old_migrate)
    sim.world.confirm_handover = True
    assert sim.new.arrival.phase == "ready" and sim.old.departure.phase == "asked"
    return sim
