"""RoomsService over a fake network: a hello yields a verified profile, and nothing else does."""

import pytest
from fakes.fake_link import FakeNetwork, make_install

from signal_rooms.daemon.service import RoomsService, ServiceError


def _service(install) -> RoomsService:
    return RoomsService(
        install.identity,
        install.state_dir,
        lambda: install.link,
        lambda: {"restarts": 0, "relay_only": False},
    )


@pytest.fixture
def pair(tmp_path):
    network = FakeNetwork()
    return make_install(network, tmp_path, "Ann"), make_install(network, tmp_path, "Ben")


def test_hello_returns_the_verified_peer_and_the_peer_sees_us(pair):
    ann, ben = pair
    reply = _service(ann).hello({"node_id": ben.identity.endpoint_id})
    assert reply["peer"]["display_name"] == "Ben"
    assert reply["peer"]["node_id"] == ben.identity.endpoint_id
    assert (reply["path"], reply["kx"]) == ("direct", "X25519MLKEM768")
    seen = _service(ben).peers()["peers"]
    assert [(p["node_id"], p["verified"]) for p in seen] == [(ann.identity.endpoint_id, True)]
    assert seen[0]["peer"]["display_name"] == "Ann"


def test_a_stored_hello_for_another_node_shows_unverified(pair):
    ann, ben = pair
    _service(ann).hello({"node_id": ben.identity.endpoint_id})
    # The sidecar claims this hello came from another node id: a replay.
    ben.link.seen[ann.identity.endpoint_id]["node_id"] = "cd" * 32
    entry = _service(ben).peers()["peers"][0]
    assert entry["verified"] is False
    assert "another node" in entry["error"]


def test_a_node_that_answers_as_someone_else_is_refused(pair):
    ann, ben = pair
    ann.link.lie_about_remote = "ef" * 32
    with pytest.raises(ServiceError):
        _service(ann).hello({"node_id": ben.identity.endpoint_id})
