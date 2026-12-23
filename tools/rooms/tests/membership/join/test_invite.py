"""Invite by name over the fake network: card, accept, vote, joined; forged cards and bad passes."""

import pytest
from fakes.join_steps import approve, confirm, new_room, pair

from signal_rooms.membership.join import (
    InviteKeys,
    accept_invite,
    advance,
    build_summary,
    create_room,
    decline_join,
    describe_cards,
    invite_people,
    invite_person,
    make_code,
    register_invite_rpc,
)
from signal_rooms.membership.join.deps import JoinError
from signal_rooms.membership.join.invite_cards import add_card, get_card, load_cards
from signal_rooms.pairing.host import PAIRED_TTL_S
from signal_rooms.store import update_room
from signal_rooms.sync import Sender
from signal_rooms.sync.peers import PeerKind


def _wire(cluster):
    """Answer the invite rpc on every install; returns each install's keys and handlers."""
    wired = {}
    for name, node in cluster.nodes.items():
        keys, handlers = InviteKeys(), {}
        register_invite_rpc(
            lambda n=node: n.deps, keys, lambda m, h, d=handlers: d.setdefault(m, h)
        )
        node.engine.register_rpc("invite_card", handlers["invite_card"])
        node.engine.register_rpc("invite_pass", handlers["invite_pass"])
        wired[name] = (keys, handlers)
    return wired


def _shared_room(cluster):
    """A made S and B joined it; returns S and A's second room R (secure)."""
    shared, code = new_room(cluster)
    pair(cluster, "b", code)
    confirm(cluster, "b", shared)
    approve(cluster, "a", shared, cluster["b"])
    assert advance(cluster["b"].deps, shared)["stage"] == "joined"
    return shared, create_room(cluster["a"].deps, "Second", "secure").room


def _sender(node, shared):
    return Sender(node.node, node.key, PeerKind.MEMBER, None, shared)


def test_invite_by_name_flow(join_cluster):
    cluster = join_cluster("ab")
    wired = _wire(cluster)
    shared, room = _shared_room(cluster)
    a, b = cluster["a"], cluster["b"]
    people = invite_people(a.deps, room)
    assert [p["key"] for p in people] == [b.key] and people[0]["via_room"] == shared
    sent = invite_person(a.deps, wired["a"][0], room, b.key)
    assert sent["delivered"]
    [card] = describe_cards(b.deps)
    assert card["invite"] == sent["invite"] and card["inviter"]["label"] == "known"
    assert accept_invite(b.deps, sent["invite"])["stage"] == "summary"
    # Reviewing doesn't use the invite up: B comes back after the pass has run out.
    cluster.clock.now += PAIRED_TTL_S + 1
    assert accept_invite(b.deps, sent["invite"])["stage"] == "summary"
    cluster.settle()
    # The ticker stamps pulls with the real time, which is behind the jumped test clock.
    b.engine.ticker.last_ok[room, a.node] = cluster.clock.now
    summary = build_summary(b.deps, room)
    assert summary["members"][0]["label_text"].startswith("known: you share")
    assert confirm(cluster, "b", room)["stage"] == "requested"
    assert describe_cards(b.deps) == []  # signing the request is what uses the card
    approve(cluster, "a", room, b)
    cluster.settle()
    assert advance(b.deps, room)["stage"] == "joined"
    ops = [
        a.engine.rooms.get(room).log.get(h).body["op"]
        for h in a.engine.rooms.get(room).log.hashes()
    ]
    assert "invite_accept" in ops
    # A second accept after joining has no card left.
    with pytest.raises(JoinError, match="No such invite"):
        accept_invite(b.deps, sent["invite"])
    # A joined member can't ask the inviter for another pass.
    with pytest.raises(ValueError, match="invite"):
        wired["a"][1]["invite_pass"]({"room": room, "invite": sent["invite"]}, _sender(b, shared))


def test_a_reviewed_invite_can_be_cancelled_and_offered_again(join_cluster):
    cluster = join_cluster("ab")
    wired = _wire(cluster)
    _, room = _shared_room(cluster)
    a, b = cluster["a"], cluster["b"]
    first = invite_person(a.deps, wired["a"][0], room, b.key)["invite"]
    accept_invite(b.deps, first)
    assert decline_join(b.deps, room) == {"declined": "forgotten"}
    assert [c["invite"] for c in describe_cards(b.deps)] == [first]
    accept_invite(b.deps, first)
    # A second card for a room we are only reviewing is taken, not "you already know this room".
    cluster.clock.now += 1
    second = invite_person(a.deps, wired["a"][0], room, b.key)
    assert second["delivered"]
    assert {c["invite"] for c in describe_cards(b.deps)} == {first, second["invite"]}
    pair(cluster, "b", make_code(a.deps, room)["code"])  # joining by code instead
    # The ticker stamps pulls with the real time, which is behind the jumped test clock.
    b.engine.ticker.last_ok[room, a.node] = cluster.clock.now
    confirm(cluster, "b", room)
    assert describe_cards(b.deps) == []  # signing uses up every card for the room


@pytest.mark.parametrize(
    ("change", "words"),
    [
        ({"inviter_node": "cd" * 32}, "isn't from the person"),
        ({"inviter_identity": "cd" * 32}, "isn't from the person"),
        ({"room": "cd" * 32}, "bad invite card"),
        ({"room": "SHARED"}, "already know"),
        ({"expires": 1}, "expired"),
    ],
)
def test_forged_cards_refused(join_cluster, change, words):
    cluster = join_cluster("ab")
    wired = _wire(cluster)
    shared, room = _shared_room(cluster)
    a, b = cluster["a"], cluster["b"]
    log = a.engine.rooms.get(room).log
    args = {
        "room": room, "room_name": "Second", "create": log.get(room).to_json(),
        "invite": "ab" * 32, "inviter_node": a.node, "inviter_identity": a.key,
        "expires": int(cluster.clock.now) + 3600,
    }  # fmt: skip
    change = {k: (shared if v == "SHARED" else v) for k, v in change.items()}
    if change.get("room") == shared:
        args["create"] = a.engine.rooms.get(shared).log.get(shared).to_json()
    with pytest.raises(ValueError, match=words):
        wired["b"][1]["invite_card"]({**args, **change}, _sender(a, shared))
    assert describe_cards(b.deps) == []


def test_card_for_a_room_we_left_is_kept(join_cluster):
    cluster = join_cluster("ab")
    wired = _wire(cluster)
    shared, _ = _shared_room(cluster)
    a, b = cluster["a"], cluster["b"]
    update_room(b.deps.state_dir, shared, status="removed")  # B was kicked from S
    create = a.engine.rooms.get(shared).log.get(shared).to_json()
    args = {
        "room": shared, "room_name": "forged", "create": create,
        "invite": "ab" * 32, "inviter_node": a.node, "inviter_identity": a.key,
        "expires": int(cluster.clock.now) + 3600,
    }  # fmt: skip
    wired["b"][1]["invite_card"](args, _sender(a, shared))
    [card] = describe_cards(b.deps)
    assert card["room_name"] != "forged"  # the name comes from the signed create entry


def test_cards_keyed_by_inviter_and_capped(tmp_path):
    def card(inviter, invite="aa" * 32, expires=1000):
        return {"invite": invite, "inviter_identity": inviter, "expires": expires}

    add_card(tmp_path, card("a1"), now=10)
    add_card(tmp_path, card("b1"), now=10)  # same invite, another inviter: no overwrite
    assert len(load_cards(tmp_path)) == 2
    with pytest.raises(JoinError, match="which inviter"):
        get_card(tmp_path, "aa" * 32)
    assert get_card(tmp_path, "aa" * 32, "b1")["inviter_identity"] == "b1"
    add_card(tmp_path, card("c1", expires=5), now=10)  # already expired: pruned on the next add
    for n in range(6):  # a flood from one inviter keeps its newest 4 and leaves the others
        add_card(tmp_path, card("f1", invite=f"{n:064x}"), now=10)
    kept = load_cards(tmp_path)
    assert [c["inviter_identity"] for c in kept].count("f1") == 4
    assert {"a1", "b1"} <= {c["inviter_identity"] for c in kept} and "c1" not in str(kept)


@pytest.mark.parametrize("case", ["not_invitee", "expired", "unknown"])
def test_invite_pass_refusals(join_cluster, case):
    cluster = join_cluster("ab")
    wired = _wire(cluster)
    shared, room = _shared_room(cluster)
    a, b = cluster["a"], cluster["b"]
    invite = invite_person(a.deps, wired["a"][0], room, b.key)["invite"]
    ask, sender = {"room": room, "invite": invite}, _sender(b, shared)
    if case == "not_invitee":
        sender = _sender(a, shared)
    elif case == "expired":
        cluster.clock.now += 86400 + 1
    else:
        ask["invite"] = "cd" * 32
    with pytest.raises(ValueError, match="invite"):
        wired["a"][1]["invite_pass"](ask, sender)
