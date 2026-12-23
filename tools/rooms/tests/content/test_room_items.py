"""Tests for RoomItems: verdicts follow the log as it changes, and posting follows the chain."""

import itertools

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fakes.content_room import ContentRoom, pub
from fakes.rules_script import NODE

from signal_rooms.content import (
    ACCEPT,
    MAX_HELD_STRANGERS,
    MAX_PENDING_PER_AUTHOR,
    PENDING,
    ContentStore,
    ItemError,
    RoomItems,
)
from signal_rooms.content import judge as judge_module
from signal_rooms.content import room_items as room_items_module


def _items(tmp_path, room, name="items"):
    return RoomItems(ContentStore(tmp_path / name, room.room))


def _post(items, room, key, n=1):
    return [
        items.post(key, room.view(), "chat", {"text": str(i)}, NODE, 1000 + i) for i in range(n)
    ]


def test_kick_arriving_later_rejects_items_past_the_cutoff(tmp_path):
    room = ContentRoom()
    room.join(room.b)
    items = _items(tmp_path, room)
    b1, b2, b3 = _post(items, room, room.b, 3)
    room.kick(room.b, 1, b1.hash)
    accepted, dropped = items.recheck(room.view())
    assert accepted == frozenset() and dropped == {b2.hash, b3.hash}
    assert [r.hash for r in items.accepted()] == [b1.hash]


def test_rotate_voiding_a_stolen_kick_restores_items(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    items = _items(tmp_path, room)
    a1, a2, a3 = _post(items, room, room.a, 3)
    before_kick = room.head
    room.kick(room.a, 1, a1.hash)  # signed by a thief holding the owner key
    _, dropped = items.recheck(room.view())
    assert dropped == {a2.hash, a3.hash}
    room.rotate(Ed25519PrivateKey.generate(), None, None, parent=before_kick)
    accepted, _ = items.recheck(room.view())
    assert accepted == {a2.hash, a3.hash}


def test_post_restarts_chain_after_readmission(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    items = _items(tmp_path, room)
    (a1,) = _post(items, room, room.a)
    room.kick(room.a, 1, a1.hash)
    room.reinstate(room.a)
    room.rebind(room.a)
    fresh = items.post(room.a, room.view(), "chat", {"text": "back"}, NODE, 2000)
    assert fresh.body["aprev"] is None and fresh.body["aseq"] == 2
    assert items.verdict(fresh.hash).status == ACCEPT
    assert items.kick_cutoff(room.view(), pub(room.a)) == (2, fresh.hash)


def test_author_keeps_posting_after_a_mode_drop(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    items = _items(tmp_path, room)
    version = items.post(room.a, room.view(), "file_version", {"path": "x"}, NODE, 1000)
    room.set_mode("secure")
    items.recheck(room.view())
    with pytest.raises(ItemError):  # the gated type is refused, the chain isn't broken
        items.post(room.a, room.view(), "file_version", {"path": "y"}, NODE, 1001)
    chat = items.post(room.a, room.view(), "chat", {"text": "still here"}, NODE, 1002)
    assert items.verdict(version.hash).gate and items.verdict(chat.hash).status == ACCEPT


def test_receiver_accepts_a_chat_chained_after_a_gate_dropped_stub(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    version = room.item(room.a, 1, None, "file_version", path="x")
    chat = room.item(room.a, 2, version.hash)
    room.set_mode("secure")
    receiver = _items(tmp_path, room)
    view = room.view()
    assert receiver.receive(room.bundle(version), view).verdict.gate
    assert receiver.receive(room.bundle(chat), view).verdict.status == ACCEPT
    store = receiver._store  # noqa: SLF001
    assert store.fields(version.hash) is None  # kept as a stub: no content
    assert store.after(version.author, 0, 5)[0] == {"record": version.to_json()}


def _equivocated(room):
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    twin = room.item(room.a, 2, a1.hash, text="other")
    return [a1, a2, twin, room.item(room.a, 3, a2.hash)]


def test_equivocation_is_order_independent_and_poisons_what_follows(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    items, view, outcomes = _equivocated(room), room.view(), set()
    for n, order in enumerate(itertools.permutations(items)):
        receiver = _items(tmp_path, room, f"r{n}")
        for item in order:
            receiver.receive(room.bundle(item), view)
        verdicts = [receiver.verdict(i.hash) for i in items]
        outcomes.add(tuple((v.status, v.poisoned) for v in verdicts))
    # a1 is fine; a2, its twin and the chat chained after a2 are all poisoned.
    assert outcomes == {(("accept", False), *(("reject", True),) * 3)}
    # The twin arriving last reports the flips on the items accepted before it.
    a1, a2, twin, a3 = items
    receiver = _items(tmp_path, room, "flips")
    for item in (a1, a2, a3):
        receiver.receive(room.bundle(item), view)
    assert receiver.receive(room.bundle(twin), view).newly_not_accepted == {a2.hash, a3.hash}


def test_receive_judges_each_item_once_when_nothing_follows_it(tmp_path, monkeypatch):
    room = ContentRoom()
    room.join(room.a)
    calls = []
    real = judge_module.judge_one
    monkeypatch.setattr(room_items_module, "judge_one", lambda *a: calls.append(1) or real(*a))
    monkeypatch.setattr(judge_module, "judge_one", lambda *a: calls.append(1) or real(*a))
    receiver, view, previous = _items(tmp_path, room), room.view(), None
    for n in range(1, 41):
        item = room.item(room.a, n, previous, text=str(n))
        receiver.receive(room.bundle(item), view)
        previous = item.hash
    assert len(calls) == 40  # in order: no follower, no fork, so no re-judging


def test_a_failed_write_forgets_the_tentative_item(tmp_path, monkeypatch):
    room = ContentRoom()
    room.join(room.a)
    receiver = _items(tmp_path, room)
    item = room.item(room.a, 1, None)

    def fail(*_):
        raise OSError("disk full")

    monkeypatch.setattr(receiver._store, "add", fail)  # noqa: SLF001
    with pytest.raises(OSError):
        receiver.receive(room.bundle(item), room.view())
    assert receiver._store.index.get(item.hash) is None  # noqa: SLF001


def test_kicked_chain_caught_up_in_order_ends_all_accepted(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    a3 = room.item(room.a, 3, a2.hash)
    room.kick(room.a, 3, a3.hash)
    receiver, view = _items(tmp_path, room), room.view()
    for item in (a1, a2):  # the recorded last item hasn't arrived: they wait
        assert receiver.receive(room.bundle(item), view).verdict.status == PENDING
    result = receiver.receive(room.bundle(a3), view)
    assert result.newly_accepted == {a1.hash, a2.hash, a3.hash}
    assert all(receiver.verdict(i.hash).status == ACCEPT for i in (a1, a2, a3))


def test_missing_fields_lists_stubs_that_could_count(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    version = room.item(room.a, 1, None, "file_version", path="x")
    chat = room.item(room.a, 2, version.hash)
    receiver, view = _items(tmp_path, room), room.view()
    receiver.receive(room.bundle(version), view)
    receiver.receive(room.bundle(chat, stub=True), view)
    assert receiver.missing_fields() == [chat.hash]


def _stored(receiver):
    return sorted(receiver.store.index._items)  # noqa: SLF001


def test_unbound_item_is_stored_and_judged_the_same_whenever_its_head_syncs(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    old_view = room.view()
    room.set_mode("full_trust")  # a new log head the old view doesn't know
    stray = room.item(room.a, 2, a1.hash, endpoint="ab" * 32, text="x")  # unbound device
    new_view = room.view()
    outcomes = []
    for name, first_view in (("pending-first", old_view), ("log-first", new_view)):
        receiver = _items(tmp_path, room, name)
        for item in (a1, a2):
            receiver.receive(room.bundle(item), new_view)
        receiver.receive(room.bundle(stray), first_view)
        receiver.recheck(new_view)
        outcomes.append(
            (receiver.verdict(a2.hash), receiver.verdict(stray.hash), _stored(receiver))
        )
    assert outcomes[0] == outcomes[1] and outcomes[0][0].status == ACCEPT
    assert stray.hash not in outcomes[0][2]  # unfit once its head synced: deleted, not kept


def test_a_kicked_key_fork_is_stored_whatever_the_order_so_a_voiding_rotate_agrees(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    a3 = room.item(room.a, 3, a2.hash)
    fork = room.item(room.a, 2, a1.hash, text="fork")
    before_kick = room.head
    room.kick(room.a, 3, a3.hash)
    kicked_view, outcomes = room.view(), []
    for name, order in (("fork-early", (a1, fork, a2, a3)), ("fork-late", (a1, a2, a3, fork))):
        receiver = _items(tmp_path, room, name)
        for item in order:
            receiver.receive(room.bundle(item), kicked_view)
        outcomes.append(receiver)
    room.rotate(Ed25519PrivateKey.generate(), None, None, parent=before_kick)  # voids the kick
    for receiver in outcomes:
        receiver.recheck(room.view())
    ours = [[r.verdict(i.hash).status for i in (a2, a3, fork)] for r in outcomes]
    assert ours[0] == ours[1] == ["reject"] * 3  # a2 and its fork equivocate; a3 follows a2
    assert _stored(outcomes[0]) == _stored(outcomes[1])


def _files(tmp_path, name):
    return len(list((tmp_path / name).glob("*.json")))


def test_a_refused_flood_from_one_kicked_key_is_capped(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    old_head = room.head
    room.kick(room.a, 1, a1.hash)
    receiver, view = _items(tmp_path, room, "flood"), room.view()
    receiver.receive(room.bundle(a1), view)
    for n in range(2, 140):  # after the cut-off, but carrying the pre-kick head
        receiver.receive(room.bundle(room.item(room.a, n, None, head=old_head)), view)
    assert _files(tmp_path, "flood") == 1 + MAX_PENDING_PER_AUTHOR


def test_fresh_keys_with_unsynced_heads_are_capped_room_wide_and_kept_as_stubs(tmp_path):
    room = ContentRoom()
    receiver, view = _items(tmp_path, room, "fresh"), room.view()
    for _ in range(MAX_HELD_STRANGERS + 40):
        stray = room.item(Ed25519PrivateKey.generate(), 1, None, head="ab" * 32)
        receiver.receive(room.bundle(stray), view)
    assert _files(tmp_path, "fresh") == MAX_HELD_STRANGERS
    assert all(receiver.store.fields(h) is None for h in receiver.store.index._items)  # noqa: SLF001


def test_a_fork_slot_keeps_two_items_and_recheck_keeps_them(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    forks = [room.item(room.a, 2, a1.hash, text=str(n)) for n in range(5)]
    receiver, view = _items(tmp_path, room, "forks"), room.view()
    for item in (a1, *forks):
        receiver.receive(room.bundle(item), view)
    receiver.recheck(view)
    assert len(receiver.store.index.hashes_at(pub(room.a), 2)) == 2


def test_a_member_item_with_an_unsynced_head_survives_a_stranger_flood(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    old_view = room.view()
    room.set_mode("full_trust")  # a log head the old view hasn't synced
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    new_view = room.view()
    receiver = _items(tmp_path, room, "stall")
    for _ in range(MAX_HELD_STRANGERS + 10):
        stray = room.item(Ed25519PrivateKey.generate(), 1, None, head="ab" * 32)
        receiver.receive(room.bundle(stray), old_view)
    assert receiver.receive(room.bundle(a1), old_view).verdict.status == PENDING
    assert receiver.receive(room.bundle(a2), old_view).verdict.status == PENDING
    receiver.recheck(new_view)  # the log head syncs
    assert [receiver.verdict(i.hash).status for i in (a1, a2)] == [ACCEPT, ACCEPT]
    a3 = room.item(room.a, 3, a2.hash)
    assert receiver.receive(room.bundle(a3), new_view).verdict.status == ACCEPT


def test_missing_links_name_the_previous_items_waiting_items_need(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    receiver = _items(tmp_path, room, "links")
    receiver.receive(room.bundle(a2), room.view())
    assert receiver.missing_links() == [a1.hash]
    receiver.receive(room.bundle(a1), room.view())
    assert receiver.missing_links() == []


def test_kicked_chain_with_off_chain_forks_gets_the_same_verdicts_in_either_order(tmp_path):
    room = ContentRoom()
    room.join(room.a)
    a1 = room.item(room.a, 1, None)
    a2 = room.item(room.a, 2, a1.hash)
    forks = [room.item(room.a, 2, a1.hash, text=f"fork{n}") for n in range(3)]
    room.kick(room.a, 2, a2.hash)
    view, outcomes = room.view(), []
    for name, order in (("forks-last", [a1, a2, *forks]), ("forks-first", [*forks, a1, a2])):
        receiver = _items(tmp_path, room, name)
        for item in order:
            receiver.receive(room.bundle(item), view)
        receiver.recheck(view)
        kept = {h: receiver.verdict(h).status for h in receiver.store.index._items}  # noqa: SLF001
        outcomes.append(kept)
    assert outcomes[0] == outcomes[1]  # same items kept, same verdicts
    assert outcomes[0][a1.hash] == outcomes[0][a2.hash] == "accept"  # the recorded chain survives
