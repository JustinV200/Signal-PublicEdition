"""Random histories against the rule in the README: ticks and reports last exactly as long as the
membership they belong to, and every member ends up holding every other's current report.

The room is a fake (fakes/report_world.py). test_membership.py covers rejoins on a real log.
"""

import json

import pytest
from fakes.report_world import ROOM, World

from signal_rooms.membership.report import optin, received, service
from signal_rooms.membership.report.build import RoomSharing
from signal_rooms.store import rooms_index

STEPS = 120
SECRET = {"ticked": ["information"], "information": "secret"}


def _write(path, data):
    """An atomic owner-only write runs icacls, far too slow for this many."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


@pytest.fixture
def new_world(tmp_path_factory, monkeypatch):
    """`new_world(seed)`: three installs in the fake room, with fast writes and a fake network."""
    for module in (optin, received, rooms_index):
        monkeypatch.setattr(module, "write_json_atomic", _write)
    monkeypatch.setattr(service, "names_from_log", lambda _: {})
    # The fake view has no room state, so our tool settings can't be judged here.
    monkeypatch.setattr(service, "room_sharing", lambda *_: RoomSharing(None))

    def make(seed: int) -> World:
        world = World(seed, tmp_path_factory.mktemp("w"))
        monkeypatch.setattr(service, "call_rpc", world.rpc)
        return world

    return make


@pytest.mark.parametrize("seed", range(8))
def test_ticks_and_reports_last_one_membership(new_world, seed):
    world = new_world(seed)
    for _ in range(3):
        for _ in range(STEPS // 3):
            world.step()
        world.settle()


def test_a_voided_kick_brings_no_old_ticks_back(new_world):
    world = new_world(0)
    owner, guest = world.pcs["a"], world.pcs["b"]
    guest.service.save_opt_in(ROOM, SECRET)
    kick = world.sign(owner, "kick", member=guest.key, refused=False)
    world.sync()
    guest.tick()  # the rooms index still says member
    world.sign(owner, "rotate", voids=kick.hash)
    world.sync()
    assert guest.content_open() and guest.shown() is None


def test_nothing_leaves_once_content_is_closed(new_world, monkeypatch):
    world = new_world(0)
    world.settle()
    owner, guest, _ = world.pcs.values()
    called = []
    monkeypatch.setattr(service, "call_rpc", lambda *args: called.append(args))
    world.sign(owner, "kick", member=guest.key, refused=False)
    world.sync()
    guest.tick()  # the rooms index still says member
    assert guest.index_status == "member" and not called


def test_a_rejoin_makes_every_report_due(new_world):
    world = new_world(0)
    world.loss = 0
    world.settle()
    owner, guest, late = world.pcs.values()
    late.online = False
    world.sign(owner, "kick", member=guest.key, refused=False)
    world.sign(owner, "reinstate", member=guest.key)
    world.sync()
    owner.tick()
    assert guest.key not in owner.holds()
    guest.tick()
    owner.tick()
    assert guest.key in owner.holds() and owner.key in guest.holds()
    late.online = True  # but its log is behind, so it will drop what it takes now
    world.now += 61
    guest.tick()
    world.sync()
    assert guest.key not in late.holds()
    world.now += 121
    guest.tick()
    assert guest.key in late.holds()


def test_an_untick_reaches_a_peer_whose_reply_was_lost(new_world):
    world = new_world(0)
    world.loss = 0
    world.settle()
    owner, guest, _ = world.pcs.values()
    for change, loss, held in ((SECRET, 1, "secret"), ({"ticked": []}, 0, None)):
        world.now, world.loss = world.now + 61, loss
        guest.service.save_opt_in(ROOM, change)
        guest.tick()
        assert owner.holds()[guest.key] == held
