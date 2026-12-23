"""Presence between real engines: typing, receipts, the switches and who gets frames."""

import threading
from pathlib import Path

from signal_rooms.presence import room_view


def _items(env, name: str) -> int:
    return env.cluster[name].engine.status()["rooms"][0]["items"]


def _files(env, name: str) -> set[tuple[str, int]]:
    """Every file under the install's state folder and room folder, with its write time."""
    node = env.cluster[name]
    roots = (node.install.state_dir, node.room.folder)
    paths = (p for root in roots for p in Path(root).rglob("*") if p.is_file())
    return {(str(p), p.stat().st_mtime_ns) for p in paths}


def _seen(env, name: str, thread: str = "chat") -> dict[str, list[str]]:
    rows = room_view(env.service[name], env.room)["seen"][thread]
    return {row["hash"]: row["readers"] for row in rows}


def _said(env, text: str) -> str:
    """A posts a chat line and everyone syncs it."""
    item = env.cluster.post("a", text)
    env.cluster.settle()
    return item


def _typing(env, name: str) -> list[str]:
    return room_view(env.service[name], env.room)["typing"]["keys"]


def test_typing_reaches_members_only_in_memory(presence):
    env = presence()
    env.meet()
    before = _files(env, "b"), _items(env, "b"), _items(env, "a")
    env.service["a"].typing(env.room, True)
    env.service["a"].typing(env.room, True)  # within 2 s: not sent again
    env.drain("a")
    assert _typing(env, "b") == [env.key("a")]
    assert sorted(node for node, _ in env.frames("a", "typing")) == sorted([env.node.b, env.node.c])
    env.service["a"].stop_typing(env.room)
    env.drain("a")
    assert _typing(env, "b") == []
    env.service["a"].typing(env.room, True)  # a stop doesn't reset the 2 s limit
    env.drain("a")
    assert len(env.frames("a", "typing")) == 4  # true and false to two members
    assert (_files(env, "b"), _items(env, "b"), _items(env, "a")) == before


def test_read_live_then_from_batch(presence):
    env = presence()
    env.meet()
    first = _said(env, "one")
    env.cluster.offline("c")
    reader = env.service["b"]
    assert reader.read(env.room, "chat", first) is True
    assert reader.read(env.room, "chat", first) is False
    env.drain("b")
    assert _seen(env, "a") == {first: [env.key("b")]}  # live, before any item
    start, posted = env.clock.now, _items(env, "b")
    for at, items in ((9, 0), (10, 1), (60, 1)):
        env.clock.now = start + at
        reader.tick()
        assert _items(env, "b") == posted + items
    second = _said(env, "two")
    reader.read(env.room, "chat", second)
    env.clock.now = start + 200
    reader.tick()
    assert _items(env, "b") == posted + 2  # "two" and the first batch: no second one yet
    env.clock.now = start + 310
    reader.tick()
    assert _items(env, "b") == posted + 3
    env.cluster.online("c")
    env.cluster.settle(3)
    assert _seen(env, "c") == {second: [env.key("b")]}  # C never got a live frame

    third = _said(env, "three")
    env.meet()
    reader.read(env.room, "chat", third)
    reader.close()  # a clean stop stores the mark and says goodbye
    assert _items(env, "b") == posted + 5
    b = next(
        m for m in room_view(env.service["a"], env.room)["members"] if m["key"] == reader.own_key
    )
    assert b["online"] is False and b["last_seen"] is not None


def test_reading_fast_sends_one_receipt_and_then_the_last_mark(presence):
    env = presence()
    env.meet()
    lines = [_said(env, f"line {i}") for i in range(5)]
    reader = env.service["b"]
    for line in lines:
        reader.read(env.room, "chat", line)
        env.drain("b")
    assert len(env.frames("b", "receipt")) == 2  # one per member
    env.clock.now += 1
    reader.tick()
    env.drain("b")
    assert len(env.frames("b", "receipt")) == 4
    env.wait(lambda: _seen(env, "a") == {lines[-1]: [env.key("b")]})


def test_receipts_off_both_ways(presence):
    env = presence()
    env.meet()
    line = _said(env, "one")
    env.service["b"].update_settings(None, False)
    items = _items(env, "b")
    assert env.service["b"].read(env.room, "chat", line) is False
    assert env.service["c"].read(env.room, "chat", line) is True
    env.drain()
    env.clock.now += 20
    env.service["b"].tick()
    assert env.frames("b", "receipt") == [] and _items(env, "b") == items
    assert _seen(env, "b") == {}
    assert _seen(env, "a") == {line: [env.key("c")]}


def test_typing_off_sends_nothing_but_still_shows_others(presence):
    env = presence()
    env.meet()
    env.service["b"].typing(env.room, True)
    env.service["b"].update_settings(False, None)  # turning it off takes the shown one back
    env.drain("b")
    assert _typing(env, "a") == []
    env.service["b"].typing(env.room, True)
    env.service["a"].typing(env.room, True)
    env.drain()
    assert len(env.frames("b", "typing")) == 4  # true and false to two members, nothing after
    assert _typing(env, "b") == [env.key("a")]


def test_dead_peer_does_not_pile_up(presence):
    env = presence()
    env.meet()
    link = env.cluster["a"].install.link
    send, release, stuck = link.send, threading.Event(), []

    def hang(target, frame, *args, **kwargs):
        if target == env.node.c:
            stuck.append(frame)
            release.wait(5)
        return send(target, frame, *args, **kwargs)

    link.send = hang
    env.cluster.offline("c")
    service, start = env.service["a"], env.clock.now
    for at in (15, 17, 19):  # typing and heartbeats while the send to C hangs
        env.clock.now = start + at
        service.tick()
        service.typing(env.room, True)
    env.wait(lambda: _typing(env, "b") == [env.key("a")])
    assert len(stuck) == 1
    release.set()
    env.drain("a")
    stuck.clear()
    beats = []
    for at in range(20, 141, 5):
        env.clock.now = start + at
        service.tick()
        env.drain("a")
        if len(stuck) > len(beats):
            beats.append(at)
    assert beats[-1] - beats[-2] == 60  # backed off to the longest wait


def test_nothing_goes_out_while_pending(presence):
    env = presence()
    env.meet()
    line = _said(env, "one")
    for sent in env.sent.values():
        sent.clear()
    env.cluster["b"].room.index_status = "pending"
    service = env.service["b"]
    env.clock.now += 20
    service.tick()
    service.typing(env.room, True)
    assert service.read(env.room, "chat", line) is False
    env.drain("b")
    assert env.sent["b"] == []
