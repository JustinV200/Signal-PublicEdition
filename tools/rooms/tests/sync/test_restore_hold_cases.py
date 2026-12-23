"""The restore hold's harder cases: clashes, rejoining, peers that hold back, a broken file."""

import json
from types import SimpleNamespace

import pytest
from fakes.restore_steps import MARKER, is_held, mark, pull, restore, snapshot
from fakes.sync_room import register

from signal_rooms.agent.service import AgentRefused, RoomAgent
from signal_rooms.content import ItemError
from signal_rooms.store import RestoreHold, RoomEntry, StoreError, add_room


def _answer_without(cluster, monkeypatch, name: str, key: str, keep) -> None:
    """`name` sends its replies with only the rows of `key` that `keep` allows."""
    engine = cluster[name].engine
    answer = engine.handle_msg

    def cut(item: dict) -> bytes:
        reply = json.loads(answer(item))
        body = reply.get("b", {})
        if key in body:
            body[key] = [row for row in body[key] if keep(row)]
        return json.dumps(reply).encode()

    monkeypatch.setattr(engine, "handle_msg", cut)


def _send_no_items(cluster, monkeypatch, name: str) -> None:
    """`name` shows its numbers in `heads` and then sends no items."""
    engine = cluster[name].engine
    answer = engine.handle_msg

    def hide(item: dict) -> bytes:
        reply = json.loads(answer(item))
        body = reply.get("b", {})
        if "items" in body and "log" not in body:
            body["items"] = []
        return json.dumps(reply).encode()

    monkeypatch.setattr(engine, "handle_msg", hide)


def test_an_older_then_a_newer_restore_needs_the_clashing_item(
    make_cluster, tmp_path, monkeypatch
) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    a = cluster["a"]
    snapshot(cluster, "a", tmp_path / "older")
    cluster.post("a", "nobody else has this")
    snapshot(cluster, "a", tmp_path / "newer")
    restore(cluster, "a", tmp_path / "older")
    assert pull(cluster, "a", "b").caught_up
    clash = cluster.post("a", "same number, other words")
    assert pull(cluster, "b", "a").ok
    restore(cluster, "a", tmp_path / "newer")

    assert a.room.items.store.get(clash) is None
    # The number b shows for us is one we have used too, so the number alone proves nothing.
    with monkeypatch.context() as patched:
        _send_no_items(cluster, patched, "b")
        assert not pull(cluster, "a", "b").caught_up
    assert is_held(cluster)
    assert pull(cluster, "a", "b").caught_up
    assert a.room.items.store.get(clash) is not None
    assert not is_held(cluster)


def test_a_removed_member_can_ask_back_and_is_held_again(make_cluster, tmp_path) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    log, a, b = cluster.log, cluster["a"], cluster["b"]
    log.kick(a.signer, b.signer)
    cluster.feed("a")
    assert pull(cluster, "b", "a").ok
    snapshot(cluster, "b", tmp_path / "copy")
    restore(cluster, "b", tmp_path / "copy")
    assert b.room.own_status() == "kicked" and not is_held(cluster, "b")

    request = log.add(b.signer, "join_request", **log.request_fields(b.signer))
    b.engine.append_entry(cluster.room_id, log.entries[-1])
    a.room.log.add(log.entries[-1])
    log.add(a.signer, "approve", request=request)
    a.room.log.add(log.entries[-1])
    a.room.refresh()
    for record in log.entries[-1:]:
        b.room.log.add(record)
    b.room.refresh()

    assert b.room.own_status() == "member" and is_held(cluster, "b")
    with pytest.raises(ItemError, match="restored"):
        cluster.post("b", "too early")
    assert pull(cluster, "b", "a").caught_up
    assert cluster.post("b", "back again")


def test_member_that_withholds_log_entries_does_not_count(make_cluster, monkeypatch) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    mark(cluster["a"])
    cluster.log.set_mode("secure")
    cluster["b"].room.log.add(cluster.log.entries[-1])
    cluster["b"].room.refresh()
    _answer_without(cluster, monkeypatch, "b", "entries", lambda _: False)
    report = pull(cluster, "a", "b")
    assert report.ok and not report.caught_up and is_held(cluster)


def test_member_with_no_number_for_us_does_not_count(make_cluster, tmp_path) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    cluster.post("a", "b never fetched this")
    snapshot(cluster, "a", tmp_path / "copy")
    restore(cluster, "a", tmp_path / "copy")
    report = pull(cluster, "a", "b")
    assert report.ok and not report.caught_up and is_held(cluster)
    assert pull(cluster, "b", "a").ok
    assert pull(cluster, "a", "b").caught_up and not is_held(cluster)


def test_pending_peer_does_not_count(make_cluster, tmp_path) -> None:
    def ask_to_join(log, signers) -> None:
        log.add(signers["c"], "join_request", **log.request_fields(signers["c"]))

    cluster = make_cluster("ab", strangers="c", prepare=ask_to_join)
    c = cluster["c"]
    register(c.install.state_dir, tmp_path / "c-home", cluster.log, cluster.log.records())
    c.engine.rooms.reload()
    cluster.open_doors()
    mark(cluster["a"])
    report = cluster["a"].engine.pull(cluster.room_id, c.signer.node)
    assert report.ok and not report.caught_up
    assert is_held(cluster) and not cluster["a"].engine.rooms.hold.seen(cluster.room_id)


def test_another_members_item_with_an_unknown_head_does_not_block(
    make_cluster, monkeypatch
) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    b = cluster["b"]
    identity = b.install.identity
    with monkeypatch.context() as patched, pytest.raises(ItemError):
        patched.setattr(type(b.room.view), "head", property(lambda _: "f" * 64))
        b.room.items.post(
            identity.identity_key,
            b.room.view,
            "chat",
            {"text": "junk head"},
            identity.endpoint_id,
            cluster.log.now,
        )
    mark(cluster["a"])
    report = pull(cluster, "a", "b")
    assert report.items == 1 and report.caught_up and not is_held(cluster)


@pytest.mark.parametrize("text", ["{broken", '{"v": 2}'])
def test_broken_hold_file_says_which_and_how_to_fix(make_cluster, tmp_path, text) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    state = cluster["a"].install.state_dir
    (state / MARKER).write_text(text, encoding="utf-8")
    fix = r'restore-hold\.json.*Replace its contents with \{"v": 1\}'
    with pytest.raises(ItemError, match=fix):
        cluster.post("a", "no")
    with pytest.raises(StoreError, match=fix):
        add_room(state, RoomEntry("ab" * 32, "New", str(tmp_path / "New"), "member", 1))
    with pytest.raises(StoreError, match=fix):
        RestoreHold(state).check()


def test_held_words_give_the_way_out_to_posts_and_agent_asks(make_cluster) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    a = cluster["a"]
    mark(a)
    way_out = f"files don't sync until then.*rooms post-anyway {cluster.room_id}"
    with pytest.raises(ItemError, match=way_out):
        cluster.post("a", "no")
    context = SimpleNamespace(component=lambda _: a.engine.content)
    with pytest.raises(AgentRefused, match=way_out):
        RoomAgent.check_can_post(SimpleNamespace(_context=context), a.room, "agent")
