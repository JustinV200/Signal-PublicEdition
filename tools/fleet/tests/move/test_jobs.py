"""The jobs contract: a PC that handed over lets go; only an arrival or the owner gives it back."""

from support.fake_ops import OldOps
from support.fake_pcs import World
from support.move_checks import assert_one_active_install, moved_to_the_question
from support.move_world import Sim

from signal_fleet.errors import FleetError
from signal_fleet.move import OATH, Oath, cancel_departure, take_back
from signal_fleet.move.departure import CLAIM_NOTE


def test_the_job_claim_is_never_on_two_pcs():
    """A to B, claim on B, B to A, claim there, then A to B again and cancel."""
    sim = Sim(World())
    for _ in range(2):
        assert sim.run(sim.old_migrate) is None
        sim.run(sim.new_migrate)
        assert not sim.old.may_apply
        sim.take_claim()
        assert sim.new.may_apply
        assert sim.move_back()
    sim.world.confirm_handover = False
    sim.run(sim.old_migrate)
    assert sim.run(sim.old_cancel) is None
    assert sim.old.may_apply and not sim.new.may_apply


def words_of_a_cancel(sim: Sim) -> str | None:
    said = []
    peer_reachable = lambda: said.append(  # noqa: E731
        cancel_departure(OldOps(sim.world, sim.old), sim.peer())
    )
    assert sim.run(peer_reachable) is None
    return said[0]


def test_no_words_after_a_no_and_a_cancel():
    sim = moved_to_the_question()
    assert words_of_a_cancel(sim) is None
    assert sim.old.jobs == "claim"


def test_a_failed_handover_keeps_the_words_for_the_cancel(monkeypatch):
    def fail(self) -> None:
        raise FleetError("the rename failed")

    monkeypatch.setattr(OldOps, "hand_over", fail)
    sim = Sim(World())
    assert sim.run(sim.old_migrate) == "the rename failed"
    assert words_of_a_cancel(sim) == CLAIM_NOTE
    assert sim.old.jobs == "let go" and sim.old.identity


def test_take_back_says_how_to_get_the_jobs_back():
    sim = Sim(World())
    sim.run(sim.old_migrate)
    sim.new.dead = sim.world.overridden = True
    words = take_back(OldOps(sim.world, sim.old), Oath("beta", OATH))
    assert words == CLAIM_NOTE and sim.old.jobs == "let go"
    assert_one_active_install(sim)


def test_a_let_go_that_cannot_be_written_stops_before_the_handover(monkeypatch):
    def stuck(self) -> None:
        raise FleetError("couldn't write runner.json")

    monkeypatch.setattr(OldOps, "let_go_of_jobs", stuck)
    sim = Sim(World())
    assert sim.run(sim.old_migrate) == "couldn't write runner.json"
    assert sim.old.identity and not sim.old.moved and sim.old.departure.phase == "asked"
    assert words_of_a_cancel(sim) is None
    assert sim.old.identity and sim.new.arrival is None


def test_a_claim_typed_since_the_arrival_survives_a_rerun():
    for extra in range(1, 60):
        sim = Sim(World())
        sim.run(sim.old_migrate)
        sim.world.faults.crash_at = ("beta", sim.world.faults.counts["beta"] + extra)
        sim.run(sim.new_migrate)
        if sim.new.arrival.phase == "placed":
            break
    assert sim.new.arrival.phase == "placed"
    sim.new.jobs = "claim"  # `jobhunt runner take`
    sim.world.faults.crash_at = None
    assert sim.run(sim.new_migrate) is None
    assert sim.new.arrival.phase == "done" and sim.new.jobs == "claim"
