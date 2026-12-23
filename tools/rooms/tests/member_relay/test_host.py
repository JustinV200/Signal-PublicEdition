"""RelayHost on a fake sidecar: what runs, who is admitted, and failing closed."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from fakes.relay_link import with_relay

from signal_rooms.choices import agreed, change_choices
from signal_rooms.member_relay import (
    Offer,
    OfferBook,
    RelayHost,
    RelayHostConfig,
    load_config,
    update_config,
)
from signal_rooms.member_relay.offers import OFFERS_FILE
from signal_rooms.member_relay.routes import build_routes
from signal_rooms.member_relay.usage import MONTHLY_BYTES, SPENT_WORDS
from signal_rooms.sidecar import SidecarError
from signal_rooms.store import load_room_settings, update_room_settings


def node_of(cluster, name: str) -> str:
    return cluster[name].install.link.node_id


class Rig:
    """One install of a cluster as the relaying PC (`a`, the owner), on a clock the test sets."""

    def __init__(self, cluster, name: str = "a") -> None:
        self.cluster, self.name, self.node = cluster, name, cluster[name]
        self.link = with_relay(self.node)
        self.now = 0.0
        state_dir = self.node.install.state_dir
        self.book = OfferBook(state_dir, allow_loopback=True)
        self.host = RelayHost(
            self.node.engine, state_dir, self.book, loopback=True, clock=lambda: self.now
        )

    def switch(self, on: bool) -> None:
        state_dir, room = self.node.install.state_dir, self.cluster.room_id

        def change(settings):
            return replace(settings, member_relay=on)

        if on:
            with agreed(self.node.engine, room) as agreement:
                change_choices(state_dir, room, agreement, change)
        else:  # turning off needs no agreement
            update_room_settings(state_dir, room, change)
        self.host.step()

    def feed_and_step(self) -> None:
        self.cluster.feed(self.name)
        self.host.step()


@pytest.fixture
def rig(make_cluster):
    return Rig(make_cluster("abc", strangers="d"))


def test_off_by_default_then_exactly_the_members(rig):
    cluster = rig.cluster
    rig.host.step()
    assert rig.link.calls == []
    rig.switch(True)
    members = {node_of(cluster, n) for n in "abc"}  # never the stranger
    assert rig.link.calls[0] == ("start", cluster.room_id, members)
    assert rig.link.routes[0]["peers"] == sorted(members - {node_of(cluster, "a")})
    rig.link.calls.clear()
    rig.host.step()
    assert rig.link.calls == []  # nothing changed
    rig.switch(False)
    assert not rig.link.running and rig.link.routes == []


def test_a_kick_restarts_without_that_node(rig):
    cluster = rig.cluster
    rig.switch(True)
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    rig.feed_and_step()
    job = rig.link.running[cluster.room_id]
    assert set(job.members) == {node_of(cluster, "a"), node_of(cluster, "b")}


def test_a_failed_restart_stops_the_old_member_set(rig):
    cluster = rig.cluster
    rig.switch(True)
    rig.link.refuse_start = True
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    rig.feed_and_step()
    assert not rig.link.running
    assert rig.host.describe(cluster.room_id)["error"]
    rig.link.refuse_start = False
    rig.now = 31.0
    rig.host.step()
    assert rig.host.describe(cluster.room_id)["running"]


@pytest.mark.parametrize("why", ["kicked", "ended", "bad settings"])
def test_it_stops_when(make_cluster, why):
    cluster = make_cluster("abc")
    rig = Rig(cluster, "b" if why == "kicked" else "a")
    rig.switch(True)
    assert rig.link.running
    if why == "kicked":
        cluster.log.kick(cluster["a"].signer, cluster["b"].signer)
    elif why == "ended":
        cluster.log.end()
    else:
        folder = rig.node.install.state_dir / "rooms" / cluster.room_id
        (folder / "settings.json").write_text("{}", encoding="utf-8")
    rig.feed_and_step()
    assert not rig.link.running
    if why != "bad settings":  # switched off for good, so coming back opens nothing
        state_dir = rig.node.install.state_dir
        assert load_room_settings(state_dir, cluster.room_id).member_relay is False


def test_a_rejoin_while_off_opens_no_port(make_cluster):
    cluster = make_cluster("abc")
    rig = Rig(cluster, "b")
    rig.switch(True)
    rig.link.calls.clear()
    owner, us = cluster["a"].signer, cluster["b"].signer
    # Kicked and back in while this PC saw nothing, with our device bound again.
    cluster.log.kick(owner, us)
    cluster.log.add(owner, "reinstate", member=us.pub)
    cluster.log.add(us, "device_rebind", endpoint=us.node)
    rig.feed_and_step()
    assert cluster["b"].engine.rooms.get(cluster.room_id).own_status() == "member"
    assert not rig.link.running and "start" not in [call[0] for call in rig.link.calls]
    state_dir = rig.node.install.state_dir
    assert load_room_settings(state_dir, cluster.room_id).member_relay is False


def test_routes_drop_a_kicked_members_offer_and_a_refusal_keeps_none(rig):
    cluster = rig.cluster
    for name in "bc":
        sender = SimpleNamespace(key=cluster[name].signer.pub, room_id=cluster.room_id)
        offer = Offer(f"https://127.0.0.1:700{ord(name) - ord('a')}", b"cert")
        rig.book.handle({"offer": offer.to_json()}, sender)
    rig.host.step()
    assert [r["relay_url"][-4:] for r in sorted(rig.link.routes, key=str)] == ["7001", "7002"]
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    rig.feed_and_step()
    assert [r["relay_url"][-4:] for r in rig.link.routes] == ["7001"]
    # A list the sidecar won't take must not leave the old routes and pins behind.
    rig.link.refuse_routes = True
    sender = SimpleNamespace(key=cluster["b"].signer.pub, room_id=cluster.room_id)
    rig.book.handle({"offer": Offer("https://127.0.0.1:7009", b"cert").to_json()}, sender)
    rig.host.step()
    assert rig.link.routes == []
    rig.link.refuse_routes = False
    rig.host.step()
    assert [r["relay_url"][-4:] for r in rig.link.routes] == ["7009"]


def test_an_address_set_during_a_start_is_kept(rig):
    state_dir = rig.node.install.state_dir
    update_config(state_dir, lambda c: RelayHostConfig("93.184.216.34"))

    def slow_status() -> dict:  # the console changes the address while we wait
        update_config(state_dir, lambda c: RelayHostConfig("93.184.216.35", ports=c.ports))
        return {"direct_addrs": []}

    rig.link.status = slow_status
    rig.host = RelayHost(rig.node.engine, state_dir, rig.book, loopback=False)
    rig.switch(True)  # the fake sidecar opens nothing
    assert rig.link.running[rig.cluster.room_id].public_ip == "93.184.216.35"
    assert load_config(state_dir).public_ip == "93.184.216.35"


def test_one_failed_status_call_leaves_the_relay_running(rig):
    rig.switch(True)

    def down() -> dict:
        raise SidecarError("slow", None)

    rig.link.status = down
    rig.link.calls.clear()
    for _ in range(4):
        rig.host.step()
    assert rig.link.running and rig.link.calls == []
    cluster = rig.cluster  # a kick still applies meanwhile, on the last addresses
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    rig.cluster.feed(rig.name)
    del rig.link.status
    rig.host.step()
    assert len(rig.link.running[cluster.room_id].members) == 2
    rig.link.status = down
    for _ in range(5):
        rig.host.step()
    assert not rig.link.running


def test_a_former_members_address_leaves_the_disk(rig):
    cluster = rig.cluster
    for name in "bc":
        sender = SimpleNamespace(key=cluster[name].signer.pub, room_id=cluster.room_id)
        rig.book.handle({"offer": Offer("https://127.0.0.1:7001", b"c").to_json()}, sender)
    rig.book.save_if_dirty()
    cluster.log.kick(cluster["a"].signer, cluster["c"].signer)
    rig.feed_and_step()
    rig.book.save_if_dirty()
    stored = (rig.node.install.state_dir / OFFERS_FILE).read_text(encoding="utf-8")
    assert cluster["b"].signer.pub in stored and cluster["c"].signer.pub not in stored


def test_rooms_take_turns_for_the_routes_and_a_big_room_rotates_its_peers():
    crowded = ([f"n{i:03}" for i in range(100)], [(f"a{i}", b"") for i in range(10)])
    small = (["m"], [("b0", b"")])
    routes, cut = build_routes([crowded, small], 0)
    assert cut and [r["relay_url"] for r in routes] == ["a0", "b0", *(f"a{i}" for i in range(1, 7))]
    covered = set(routes[0]["peers"]) | set(build_routes([crowded], 1)[0][0]["peers"])
    assert covered == set(crowded[0])


def test_a_new_sidecar_gets_everything_again(rig):
    rig.switch(True)
    rig.node.install.link = rig.link.inner
    fresh = with_relay(rig.node)
    rig.host.step()
    assert [call[0] for call in fresh.calls] == ["start", "routes"]


def test_spent_month_stops_relays_and_offers_until_the_next(rig):
    rig.switch(True)
    wall = [0.0]  # 1970-01
    rig.host._usage._clock = lambda: wall[0]
    rig.link.used = MONTHLY_BYTES
    rig.host.step()
    assert not rig.link.running and rig.host.own_offers() == {}
    assert rig.host.describe(rig.cluster.room_id)["error"] == SPENT_WORDS
    wall[0] = 40 * 86400.0  # February
    rig.host.step()
    shown = rig.host.describe(rig.cluster.room_id)
    assert shown["running"] and shown["error"] is None


def test_a_failed_usage_read_leaves_the_relay_running(rig):
    rig.switch(True)
    rig.link.used = None
    rig.link.calls.clear()
    rig.host.step()
    assert rig.link.running and rig.link.calls == []
