"""The identity's rename and back, on a throwaway rooms folder."""

import json

import pytest
from support.fake_machine import Crash, make_paths

from signal_fleet.errors import Refused, StillRunning
from signal_fleet.machine import hand_over, handover, identity_is_moved, proof, take_back

from .test_proof import other_process_holding


@pytest.fixture
def paths(tmp_path):
    paths = make_paths(tmp_path)
    paths.rooms_state.mkdir(parents=True)
    (paths.rooms_state / "identity.json").write_text("key")
    yield paths
    proof.release(proof.lock_path(paths, "rooms"))


def files(paths):
    return {p.name for p in paths.rooms_state.iterdir()} - {"daemon.lock"}


def test_handover_needs_the_rooms_lock(paths):
    with pytest.raises(Refused, match="lock"):
        hand_over(paths)
    assert files(paths) == {"identity.json"}

    proof.hold(proof.lock_path(paths, "rooms"))
    hand_over(paths)

    assert files(paths) == {"identity.moved.json"}
    assert identity_is_moved(paths)
    with pytest.raises(Refused):
        hand_over(paths)


def test_take_back_holds_rooms_first(paths, monkeypatch):
    proof.hold(proof.lock_path(paths, "rooms"))
    hand_over(paths)
    proof.release(proof.lock_path(paths, "rooms"))

    def die(source, target):
        raise Crash

    with monkeypatch.context() as patch:
        patch.setattr(handover, "move_file", die)
        with pytest.raises(Crash):
            take_back(paths)
    assert files(paths) == {"identity.moved.json", "restore-hold.json"}

    take_back(paths)
    take_back(paths)

    assert files(paths) == {"identity.json", "restore-hold.json"}
    assert json.loads((paths.rooms_state / "restore-hold.json").read_text()) == {"v": 1}
    assert not proof.is_held(proof.lock_path(paths, "rooms"))


def test_take_back_refuses_two_identities_and_a_running_daemon(paths):
    with other_process_holding(proof.lock_path(paths, "rooms")), pytest.raises(StillRunning):
        take_back(paths)
    (paths.rooms_state / "identity.moved.json").write_text("another")

    with pytest.raises(Refused, match="both"):
        take_back(paths)

    assert files(paths) == {"identity.json", "identity.moved.json"}
