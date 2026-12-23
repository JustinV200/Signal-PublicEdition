"""AgentBridge with a fake subscription: lines become console events in order; a drop reconnects."""

import asyncio

import pytest
from fakes.fake_stream import TREE, FakeStream

from signal_console.agents import DaemonError
from signal_console.agents.bridge import AgentBridge, LiveView, ViewerPresence, bridge
from signal_console.agents.bridge.translate import console_events, message_id_for, scrub_tree
from signal_console.server import EventHub

OLD = {"message_id": "msg-0", "part": 0, "text": "earlier", "interrupted": False}
NEW = {"message_id": "msg-1", "part": 0, "text": "missed", "interrupted": False}


def _line(kind, agent="main-id", **fields):
    return {"type": kind, "agent": agent, "seq": 1, "turn_id": "t-1", **fields}


def _bridge(tmp_path, fake, dropped):
    hub = EventHub(tmp_path / "history.jsonl")
    presence = ViewerPresence(fake.call)
    return hub, AgentBridge(fake, hub, lambda ids, why: dropped.append((ids, why)), presence)


async def test_lines_become_console_events_in_order(tmp_path):
    script = [
        {"type": "snapshot", "tree": TREE},
        {
            "type": "history",
            "agent": "main-id",
            "seq": 3,
            "messages": [OLD, NEW],
            "streaming": {"message_id": "msg-2", "part": 0, "text": "Hel"},
        },
        _line("delta", message_id="msg-2", part=0, text="lo"),
        _line("message", agent="mgr-1", message_id="m-9", part=0, text="done", interrupted=False),
        _line("note", text="Context compacted (auto)", priority="normal"),
        _line(
            "approval",
            id="a-0123abcd",
            route="console",
            repo="Signal",
            tool="Bash",
            description="rm x",
        ),
        _line("approval_resolved", id="a-0123abcd", allow=False, outcome="timed_out"),
        _line("dropped", turn_ids=["t-7"], reason="stopped"),
        _line("state", state="idle", error=None, agent="mgr-1"),
    ]
    fake, dropped = FakeStream(script), []
    hub, agent_bridge = _bridge(tmp_path, fake, dropped)
    # The feed already kept OLD (the console restarted), so the snapshot doesn't repeat it.
    hub.publish("message", {"id": message_id_for("main-id", OLD), "text": "earlier"})
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        events = []
        while len(events) < 9:  # the daemon's up/down events come between these
            name, data = await asyncio.wait_for(queue.get(), 2)
            if name != "daemon":
                events.append((name, data))
    finally:
        task.cancel()

    assert [name for name, _ in events] == [
        "tree",
        "message",
        "streaming",
        "delta",
        "message",
        "note",
        "approval",
        "approval_resolved",
        "tree",  # the state event asks for the tree again
    ]
    assert "repo_path" not in events[0][1]["tree"]["main"]  # no local paths on any page
    assert events[1][1]["text"] == "missed"
    assert dropped == [(["t-7"], "stopped")]
    # A page opening now gets main's part so far, and no card (it was resolved).
    replay = agent_bridge.view.replay()
    assert [(name, data.get("text")) for name, data in replay if name == "streaming"] == [
        ("streaming", "Hello")
    ]
    assert not [name for name, _ in replay if name == "approval"]


def test_question_lines_become_question_events():
    question = {
        "question": "Ship?",
        "header": "Go",
        "options": [],
        "multi_select": True,
        "recommended": "Yes",
    }
    asked = _line("question", id="q-0123abcd", route="console", asker="mgr-1", repo="Signal")
    [(name, data)] = console_events({**asked, "questions": [question]})
    assert (name, data["id"], data["asker"]) == ("question", "q-0123abcd", "mgr-1")
    assert data["questions"] == [
        {
            "question": "Ship?",
            "header": "Go",
            "options": [],
            "multiSelect": True,
            "recommended": "Yes",
        }
    ]
    fields = ("room", "roomName", "ask", "note", "askerId", "askerKey")
    assert [data[field] for field in fields] == [None] * 6
    assert data["fromRoom"] is False
    # A room agent's question carries six more; anything but text becomes null.
    room = {"room": "c0de", "room_name": "Website project", "ask": ["a1"], "note": 7}
    room |= {"asker_id": "K7Q4-MZ2A", "asker_key": "ab" * 32}
    [(_, data)] = console_events({**asked, **room, "questions": [question]})
    assert [data[field] for field in fields] == [
        "c0de",
        "Website project",
        None,
        None,
        "K7Q4-MZ2A",
        "ab" * 32,
    ]
    # Only odd values still mark it as a room's; empty ones don't.
    for odd, is_room in (({"room": 5}, True), ({"note": ""}, False)):
        [(_, data)] = console_events({**asked, **odd, "questions": [question]})
        assert data["fromRoom"] is is_room
    resolved = _line("question_resolved", id="q-0123abcd", outcome="skipped")
    [(name, data)] = console_events(resolved)
    assert (name, data["questionId"], data["outcome"]) == (
        "question_resolved",
        "q-0123abcd",
        "skipped",
    )


async def _throttled_events(queue, count):
    """The next `count` throttled_mode events' data."""
    found = []
    while len(found) < count:
        name, data = await asyncio.wait_for(queue.get(), 2)
        if name == "throttled_mode":
            found.append(data)
    return found


async def test_pages_follow_throttled_mode_and_are_told_when_the_daemon_is_too_old(
    tmp_path, monkeypatch
):
    monkeypatch.setattr(bridge, "REFRESH_GAP_S", 0.0)
    lines = asyncio.Queue()
    fake = FakeStream([{"type": "snapshot", "tree": TREE}, lines])
    hub, agent_bridge = _bridge(tmp_path, fake, [])
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        assert await _throttled_events(queue, 1) == [{"on": None}]
        # The daemon says it changed (the CLI, a shell, the phone), and the page is told.
        fake.throttled = {"on": True, "agents": 2, "working": 2, "waiting": 3}
        lines.put_nowait(_line("throttled_mode", agent=""))
        assert await _throttled_events(queue, 1) == [fake.throttled]
    finally:
        task.cancel()
    assert ("throttled_mode", fake.throttled) in agent_bridge.view.replay()


async def test_dropped_connection_reconnects_and_resends_the_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "RETRY_START_S", 0.0)

    def snapshot(manager_id):  # told apart from the tree op's answer (TREE, no managers)
        return {"type": "snapshot", "tree": {"main": None, "managers": [{"id": manager_id}]}}

    fake = FakeStream(
        [snapshot("before"), DaemonError("dropped for reading events too slowly")],
        [snapshot("after"), asyncio.Queue()],  # then stays connected
    )
    hub, agent_bridge = _bridge(tmp_path, fake, [])
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        snapshots = []
        while len(snapshots) < 2:
            name, data = await asyncio.wait_for(queue.get(), 2)
            managers = data["tree"]["managers"] if name == "tree" else []
            snapshots += [node["id"] for node in managers]
    finally:
        task.cancel()

    assert (fake.subscribes, snapshots) == (2, ["before", "after"])


async def test_daemon_up_and_down_reach_the_pages_once_per_change(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "RETRY_START_S", 0.0)
    fake = FakeStream(
        [DaemonError("refused")],
        [DaemonError("refused")],  # still down: sends nothing
        [{"type": "snapshot", "tree": TREE}, DaemonError("dropped")],
        [asyncio.Queue()],
    )
    hub, agent_bridge = _bridge(tmp_path, fake, [])
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        seen = []
        while len(seen) < 3:
            name, data = await asyncio.wait_for(queue.get(), 2)
            if name == "daemon":
                seen.append(data["up"])
    finally:
        task.cancel()

    assert seen == [False, True, False]
    assert ("daemon", {"up": False}) in agent_bridge.view.replay()


async def test_a_stray_error_in_the_tree_refresh_does_not_stop_the_bridge(tmp_path):
    fake = FakeStream()
    asked = []

    async def call(op, args=None):  # the first tree ask hits a bug, the next works
        asked.append(op)
        if len(asked) == 1:
            raise RuntimeError("stray")
        return await FakeStream.call(fake, op, args)

    fake.call = call
    hub, agent_bridge = _bridge(tmp_path, fake, [])
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        agent_bridge._refresh_wanted.set()
        await asyncio.sleep(0.05)
        agent_bridge._refresh_wanted.set()
        name, _ = await asyncio.wait_for(queue.get(), 2)
    finally:
        task.cancel()

    assert (name, task.done()) == ("tree", False)


def test_a_waiting_question_is_replayed_until_it_resolves():
    view = LiveView()
    view.apply("question", {"id": "q-0123abcd", "questions": []})
    view.apply("question", {"id": "q-4567cdef", "questions": []})
    view.apply("question_resolved", {"questionId": "q-4567cdef"})
    assert [data["id"] for name, data in view.replay() if name == "question"] == ["q-0123abcd"]
    view.apply("question_resolved", {"questionId": "q-0123abcd"})
    assert not [name for name, _ in view.replay() if name == "question"]


async def test_tick_rereads_tree_and_skips_unchanged(tmp_path, monkeypatch):
    monkeypatch.setattr(bridge, "TREE_TICK_S", 0.02)
    fake = FakeStream()
    hub, agent_bridge = _bridge(tmp_path, fake, [])
    queue = hub.subscribe()
    task = asyncio.create_task(agent_bridge.run())
    try:
        await asyncio.sleep(0.4)  # several ticks, the same tree each time
    finally:
        task.cancel()
    published = []
    while not queue.empty():
        published.append(queue.get_nowait()[0])
    assert len([call for call in fake.calls if call[0] == "tree"]) > 1  # the tick read it again
    assert published.count("tree") == 1  # ... but the unchanged tree went out once


@pytest.mark.parametrize(
    "flag",
    [{}, {"needs_owner_at": "2026-12-21 14:02:03"}, {"needs_owner_at": None}],
    ids=["a new mark's note", "a raise", "a clear"],
)
async def test_a_note_asks_for_the_tree_again(tmp_path, flag):
    lines = asyncio.Queue()
    fake = FakeStream([lines])
    _, agent_bridge = _bridge(tmp_path, fake, [])
    task = asyncio.create_task(agent_bridge.run())
    try:
        lines.put_nowait(_line("note", text="changed", priority="low", **flag))
        await asyncio.sleep(0.05)
    finally:
        task.cancel()
    assert [op for op, _ in fake.calls if op == "tree"] == ["tree"]  # no snapshot: only the note


def test_the_room_mark_and_flag_survive_the_path_scrub():
    mark = {"room": "ab" * 32, "cause": "room_text", "via": None, "at": None}
    node = {"id": "m", "repo_path": "C:\\x", "room_mark": mark, "needs_owner_at": " 14:02 "}
    main = {"id": "main-id", "room_mark": None, "needs_owner_at": None}
    tree = scrub_tree({"main": main, "managers": [node]})
    assert tree == {
        "main": main,
        "managers": [{"id": "m", "room_mark": mark, "needs_owner_at": " 14:02 "}],
    }


@pytest.mark.parametrize(
    ("sent", "expected"), [(True, True), (False, False), (None, False), ("yes", False)]
)
def test_approval_is_whole_only_when_the_daemon_says_true(sent, expected):
    fields = {"id": "a-1", "route": "console", "repo": "r", "tool": "Bash", "description": "x"}
    line = _line("approval", **fields, **({} if sent is None else {"is_whole": sent}))
    [(name, data)] = console_events(line)
    assert (name, data["isWhole"]) == ("approval", expected)


def test_a_model_named_by_its_file_reaches_no_page_as_a_path():
    path = "/home/someone/models/q4.gguf"
    node = {
        "id": "m",
        "model": f"local/{path}",
        "model_label": f"{path}, local",
        "model_why": f"Local first: {path} passed its building trial.",
        "subagents": [{"id": "s", "model": "C:\\models\\a.gguf", "model_label": "org/name"}],
    }

    scrubbed = scrub_tree({"main": node, "managers": []})["main"]

    assert scrubbed == {
        "id": "m",
        "model": "local/q4.gguf",
        "model_label": "q4.gguf, local",
        "model_why": "Local first: q4.gguf passed its building trial.",
        "subagents": [{"id": "s", "model": "a.gguf", "model_label": "org/name"}],
    }
