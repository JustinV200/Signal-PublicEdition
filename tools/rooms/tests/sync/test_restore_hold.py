"""The restore hold: a restored room signs nothing numbered until it has caught up with everyone."""

import io
import json

import pytest
from fakes.restore_steps import (
    MARKER,
    code_fields,
    is_held,
    mark,
    number,
    pull,
    restore,
    snapshot,
)

from signal_rooms.cli import main
from signal_rooms.content import ItemError
from signal_rooms.membership.entry_signer import Draft, EntryRefused, append_draft, draft_entry
from signal_rooms.sidecar import SidecarError
from signal_rooms.store import RestoreHold, RoomEntry, StoreError, add_room
from signal_rooms.sync.rooms import RoomSet, trial


def test_restored_room_never_reuses_a_number(make_cluster, tmp_path) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    a = cluster["a"]
    snapshot(cluster, "a", tmp_path / "copy")
    posted = [cluster.post("a", f"after the snapshot {n}") for n in range(3)]
    key = a.signer.key
    draft = Draft("code_create", code_fields(cluster, "ab"), cluster.log.now + 10)
    append_draft(a.engine, cluster.room_id, key, draft)
    assert pull(cluster, "b", "a").ok
    restore(cluster, "a", tmp_path / "copy")

    assert is_held(cluster) and a.engine.status()["rooms"][0]["restore_hold"]
    assert not a.engine.content.can_post(cluster.room_id, "chat")
    with pytest.raises(ItemError, match="restored"):
        cluster.post("a", "too early")
    with pytest.raises(EntryRefused, match="restored"):
        append_draft(a.engine, cluster.room_id, key, draft)
    with pytest.raises(EntryRefused, match="restored"):
        draft_entry(a.room, key, "code_create", code_fields(cluster, "cd"), cluster.log.now)
    with pytest.raises(ValueError, match="restored"):
        a.engine.append_entry(cluster.room_id, cluster.log.entries[-1])

    assert pull(cluster, "a", "b").caught_up
    assert not is_held(cluster)
    new = cluster.post("a", "after catching up")
    assert number(cluster, "a", new) == number(cluster, "b", posted[-1]) + 1
    pull(cluster, "b", "a")
    assert cluster.has("b", [new])["accepted"] == [new]


def test_waits_for_every_member(make_cluster, tmp_path) -> None:
    cluster = make_cluster("abc")
    cluster.settle()
    for n in range(9):
        cluster.post("a", str(n))
    cluster.settle()
    snapshot(cluster, "a", tmp_path / "copy")
    cluster.offline("b")
    late = [cluster.post("a", f"only c {n}") for n in range(3)]
    assert pull(cluster, "c", "a").ok
    cluster.online("b")
    restore(cluster, "a", tmp_path / "copy")

    assert pull(cluster, "a", "b").caught_up
    assert is_held(cluster)
    assert pull(cluster, "a", "c").caught_up
    assert not is_held(cluster)
    assert number(cluster, "a", cluster.post("a", "next")) == number(cluster, "c", late[-1]) + 1


def test_member_that_hides_items_does_not_count(make_cluster, tmp_path, monkeypatch) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    snapshot(cluster, "a", tmp_path / "copy")
    cluster.post("a", "kept by b")
    assert pull(cluster, "b", "a").ok
    restore(cluster, "a", tmp_path / "copy")
    answer = cluster["b"].engine.handle_msg

    def hide(item: dict) -> bytes:
        """b shows its number for us in `heads`, then sends no items."""
        reply = json.loads(answer(item))
        body = reply.get("b", {})
        if "items" in body and "log" not in body:
            body["items"] = []
        return json.dumps(reply).encode()

    monkeypatch.setattr(cluster["b"].engine, "handle_msg", hide)
    report = pull(cluster, "a", "b")
    assert report.ok and not report.caught_up
    assert is_held(cluster)


def test_skipped_entries_do_not_block_release(make_cluster, monkeypatch) -> None:
    cluster = make_cluster("ab", strangers="c")
    cluster.settle()
    mark(cluster["a"])
    # a's gate skips a join request over its cap, without an offense; b holds it.
    monkeypatch.setattr(trial, "MAX_NEW_JOINS", 0)
    stranger = cluster["c"].signer
    cluster.log.add(stranger, "join_request", **cluster.log.request_fields(stranger))
    cluster["b"].room.log.add(cluster.log.entries[-1])
    cluster["b"].room.refresh()
    report = pull(cluster, "a", "b")
    assert report.caught_up and report.entries == 0
    assert not is_held(cluster)


def test_unreadable_rooms_index_keeps_rooms_held(make_cluster) -> None:
    cluster = make_cluster("ab")
    a = cluster["a"]
    mark(a)
    index = a.install.state_dir / "rooms.json"
    good = index.read_bytes()
    index.write_text("{broken", encoding="utf-8")
    a.engine.rooms.reload()
    assert is_held(cluster)
    index.write_bytes(good)
    a.engine.rooms.reload()
    assert is_held(cluster)


@pytest.mark.parametrize("text", ["{broken", '{"v": 2}', '{"v": 1, "released": "all"}'])
def test_unreadable_hold_file_holds_and_is_left_alone(tmp_path, text) -> None:
    hold_file = tmp_path / MARKER
    hold_file.write_text(text, encoding="utf-8")
    hold = RestoreHold(tmp_path)
    assert not hold.is_released("room") and hold.seen("room") == frozenset()
    with pytest.raises(StoreError):
        hold.release("room")
    assert hold_file.read_text(encoding="utf-8") == text


def test_cut_short_pull_keeps_the_hold(make_cluster, tmp_path) -> None:
    cluster = make_cluster("ab")
    cluster.settle()
    cluster.post("b", "one")
    mark(cluster["a"])
    link = cluster["a"].install.link
    send = link.send

    def cut(node, frame, timeout_ms=None):
        if b"want_items" in frame:
            raise SidecarError("gone")
        return send(node, frame, timeout_ms=timeout_ms)

    link.send = cut
    assert not pull(cluster, "a", "b").ok
    assert is_held(cluster) and not cluster["a"].engine.rooms.hold.seen(cluster.room_id)


def test_room_alone_is_not_held(make_cluster) -> None:
    cluster = make_cluster("a")
    mark(cluster["a"])
    assert not is_held(cluster)
    assert cluster.post("a", "hello")


def test_new_room_is_not_held(tmp_path) -> None:
    (tmp_path / MARKER).write_text('{"v": 1}', encoding="utf-8")
    add_room(tmp_path, RoomEntry("ab" * 32, "New", str(tmp_path / "New"), "member", 1))
    assert RestoreHold(tmp_path).is_released("ab" * 32)


def test_hold_and_seen_survive_a_restart(make_cluster) -> None:
    cluster = make_cluster("abc")
    cluster.settle()
    a = cluster["a"]
    mark(a)
    assert pull(cluster, "a", "b").caught_up
    restarted = RoomSet(a.install.state_dir, a.signer.pub)
    restarted.reload()
    assert restarted.get(cluster.room_id).is_held()
    assert restarted.hold.seen(cluster.room_id) == {cluster["b"].signer.pub}


class _Terminal(io.StringIO):
    def isatty(self) -> bool:
        return True


def test_post_anyway_needs_a_terminal_and_one_member(make_cluster, monkeypatch, capsys) -> None:
    cluster = make_cluster("abc")
    cluster.settle()
    a = cluster["a"]
    mark(a)
    monkeypatch.setattr(
        "signal_rooms.cli.commands.post_anyway.state_dir", lambda: a.install.state_dir
    )
    monkeypatch.setattr(
        "signal_rooms.cli.commands.post_anyway.public_keys", lambda _: (a.signer.pub, "")
    )
    command = ["post-anyway", cluster.room_id]

    assert main(command) == 1
    assert "terminal" in capsys.readouterr().err
    out = _Terminal()
    monkeypatch.setattr("sys.stdout", out)
    monkeypatch.setattr("sys.stdin", _Terminal(f"{cluster.log.name}\n"))
    assert main(command) == 1
    assert "at least one member" in capsys.readouterr().err
    assert pull(cluster, "a", "b").caught_up
    monkeypatch.setattr("sys.stdin", _Terminal("wrong name\n"))
    assert main(command) == 1
    assert is_held(cluster)
    monkeypatch.setattr("sys.stdin", _Terminal(f"{cluster.log.name}\n"))
    assert main(command) == 0
    assert not is_held(cluster)
    assert "Not caught up with:" in out.getvalue()


def test_hold_file_with_a_byte_order_mark_is_read(tmp_path) -> None:
    (tmp_path / MARKER).write_bytes(b'\xef\xbb\xbf{"v": 1}\r\n')
    hold = RestoreHold(tmp_path)
    hold.check()
    hold.release("room")
    assert hold.is_released("room") and not hold.is_released("other")
