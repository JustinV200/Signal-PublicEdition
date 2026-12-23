"""Fixed cases of the move order: the attack's breaks and the ones named in the plan."""

import pytest
from support.fake_pcs import World
from support.move_world import Peer, Sim

from signal_fleet.move import WasOn

from support.move_checks import assert_one_active_install, moved_to_the_question  # isort: skip


@pytest.mark.parametrize("lost", ["old", "new"])
def test_a_dead_pc_never_leaves_signal_stuck_off(lost):
    """Attack break 2."""
    sim = moved_to_the_question()
    sim.world.overridden = True
    if lost == "old":
        sim.old.dead = True
        assert sim.run(sim.finish_alone) is None
        assert sim.new.identity and sim.new.enabled == sim.new.truth
    else:
        sim.run(sim.old_migrate)  # handed over and released, never finished there
        sim.new.dead = True
        assert sim.run(sim.take_back) is None
        assert sim.old.identity and sim.old.enabled == sim.old.truth
    assert_one_active_install(sim)


def test_a_crash_right_after_the_rename_still_releases():
    """Attack break 6: the handover is the identity's own rename, whatever was saved."""
    # The first op of the old PC's run whose crash leaves the identity renamed.
    for extra in range(1, 60):
        sim = moved_to_the_question()
        sim.world.faults.crash_at = ("alpha", sim.world.faults.counts["alpha"] + extra)
        sim.run(sim.old_migrate)
        if sim.old.moved:
            break
    assert sim.old.moved and sim.old.departure.phase == "asked"
    sim.world.faults.crash_at = None
    sim.run(sim.old_migrate)
    sim.run(sim.new_migrate)
    assert sim.new.identity and sim.old.departure.phase == "finished"


def test_a_cancel_after_a_crash_between_switches_restores_every_tool():
    """Attack break 8."""
    for number in range(1, 40):
        sim = Sim(World())
        sim.world.faults.crash_at = ("alpha", number)
        sim.run(sim.old_migrate)
        sim.world.faults.crash_at = None
        sim.run(sim.old_cancel)
        assert sim.run(sim.new_cancel) is None
        assert_one_active_install(sim)
        assert sim.old.enabled == set(sim.old.registered)


def test_no_then_cancel():
    sim = moved_to_the_question()
    said = sim.run(lambda: sim.old_cancel(reachable=False))
    assert "didn't answer" in said and sim.old.away and not sim.old.enabled
    assert sim.run(sim.old_cancel) is None
    assert sim.old.enabled == set(sim.old.registered) and sim.new.arrival is None
    assert_one_active_install(sim)


def test_a_false_finish_alone_then_cancel():
    sim = moved_to_the_question()
    sim.old.dead = sim.world.overridden = True
    assert sim.run(sim.finish_alone) is None
    sim.old.dead = False  # it wasn't gone after all
    sim.world.woken = sim.old
    for reachable in (False, True):
        assert sim.run(lambda reachable=reachable: sim.old_cancel(reachable)) is not None
        assert sim.old.away and not sim.old.running
    assert sim.run(sim.old_migrate) is None
    assert not sim.old.identity and sim.old.departure.phase == "finished"


def move(sim: Sim) -> None:
    assert sim.run(sim.old_migrate) is None
    assert sim.run(sim.new_migrate) is None
    assert sim.new.arrival.phase == "done"


def moved_and_one_switched_off() -> Sim:
    """A to B, then rooms is turned off at B, and the way back is next."""
    sim = Sim(World())
    move(sim)
    assert sim.new.tools_of(sim.new.enabled) == {"console", "rooms", "trading", "jobhunt"}
    for switches in (sim.new.enabled, sim.new.running, sim.new.truth):
        switches.discard("signal-rooms")
    assert sim.move_back()
    return sim


def check_back_at_alpha(sim: Sim) -> None:
    alpha, beta = sim.new, sim.old
    # Digest isn't at beta, so it doesn't come back by itself: a checklist line says so (T4b).
    assert alpha.tools_of(alpha.enabled) == {"console", "trading", "jobhunt"}
    assert not beta.enabled and alpha.identity


def test_moving_back_turns_on_what_was_on():
    clean = moved_and_one_switched_off()
    before = dict(clean.world.faults.counts)
    move(clean)
    check_back_at_alpha(clean)
    for name, ops in clean.world.faults.counts.items():
        for number in range(before[name] + 1, ops + 1):
            sim = moved_and_one_switched_off()
            sim.world.faults.crash_at = (name, number)
            sim.run(sim.old_migrate)
            sim.run(sim.new_migrate)
            sim.world.faults.crash_at = None
            sim.run(sim.old_migrate)
            sim.run(sim.new_migrate)
            check_back_at_alpha(sim)


def test_a_cancelled_move_back_leaves_the_pc_moved_away():
    sim = Sim(World())
    move(sim)
    assert sim.move_back()
    sim.world.confirm_handover = False
    sim.run(sim.old_migrate)
    assert sim.run(sim.old_cancel) is None
    alpha, beta = sim.new, sim.old
    assert alpha.away == ("moved", "beta") and not alpha.enabled
    assert beta.tools_of(beta.enabled) == {"console", "rooms", "trading", "jobhunt"}
    # take-back on alpha, beta being gone for good, still works.
    assert sim.move_back() is False
    sim.old, sim.new = alpha, beta
    beta.dead = True
    assert sim.run(sim.take_back) is None
    assert alpha.identity and alpha.away is None


def test_what_a_saved_list_says_is_on():
    units = ("signal-jobhunt.service", "signal-jobhunt.timer")
    tools = {"signal-jobhunt.timer": "jobhunt", "signal-mail.service": "mail"}
    was_on = WasOn(units, (*units, "signal-mail.service", "Claude Remote"), True, tools)
    # A cancel must never start a job run.
    assert was_on.running == ("signal-jobhunt.timer", "signal-mail.service", "Claude Remote")
    assert was_on.tools_on() == ("jobhunt", "mail", "sessions")


def test_a_file_that_never_arrives_whole_is_left_and_named(monkeypatch):
    def all_but_one(self, listing, keys):
        def request(arriving):
            for entry in listing.entries:
                if entry.rel != "a.txt":
                    self.new.staged[entry.key] = (entry.size, entry.mtime_ns)
            return [entry.key for entry in listing.entries if entry.rel == "a.txt"]

        return self._call(request)

    monkeypatch.setattr(Peer, "send_files", all_but_one)
    sim = Sim(World())

    assert sim.run(sim.old_migrate) is None

    listing = sim.arriving(sim.new).listing_now
    assert [entry.rel for entry in listing.entries] == ["live.log"]
    assert [note.words.split()[0] for note in listing.notes] == ["signal/a.txt"]
    assert sim.old.departure.phase == "finished"
