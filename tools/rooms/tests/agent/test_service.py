"""RoomAgent on a real cluster: an ask found a runner and is answered once; status and the
read-only run."""

import threading
import time

import pytest
from fakes.agent_world import FakeSessions
from fakes.sync_cluster import ClusterFactory

from signal_rooms.agent import (
    AgentRefused,
    AgentUnavailable,
    RoomAgent,
    info,
    read_only,
    runner,
    stop_asks,
)
from signal_rooms.chat import RoomChat
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.membership.admin import admin_deps, change_setting


@pytest.fixture
def cluster(tmp_path, monkeypatch):
    monkeypatch.setattr(runner, "POLL_S", 0)
    factory = ClusterFactory(tmp_path)
    yield factory.make("ab")
    factory.close()


def settle_until(cluster, ready, step=lambda: None):
    """Sync (and `step`) until `ready()`: frames cross on the inbox threads, so it can lag."""
    deadline = time.monotonic() + 20
    while not ready():
        assert time.monotonic() < deadline
        cluster.settle()
        step()
        time.sleep(0.05)


def agent_on(cluster, name, sessions):
    node = cluster[name]
    install, engine = node.install, node.engine
    context = DaemonContext(install.identity, install.state_dir, None, engine.link)
    chat = RoomChat(
        lambda: engine.content,
        install.state_dir,
        install.identity.identity_public_key,
        engine.rooms.get,
    )
    for component, value in (("sync", engine), ("room_content", engine.content), ("chat", chat)):
        context.add_component(component, value)
    return RoomAgent(context, sessions), chat


def test_ask_on_a_real_cluster_is_answered_once(cluster):
    room = cluster.room_id
    daemon = FakeSessions(time.time, duration=0)
    a, a_chat = agent_on(cluster, "a", daemon)
    b, b_chat = agent_on(cluster, "b", FakeSessions(time.time))
    value = {"runs_on": "owner", "member": None, "include": [], "exclude": []}
    change_setting(admin_deps(a._context), room, "payer", value)  # signing it is consent
    cluster.settle()
    cluster["a"].engine.register_rpc("agent_offer", a.offers.handle, "read_only_agent")
    a.publish(room)
    posted = b.ask(room, "what changed?")
    assert posted["runner"] == cluster["a"].signer.pub
    replied = lambda: len(b_chat.thread(room, "agent").messages) == 2  # noqa: E731
    settle_until(cluster, replied, a.runner(room).tick)
    again, _ = agent_on(cluster, "a", daemon)  # a restart
    again.runner(room).tick()
    cluster.settle()
    thread = b_chat.thread(room, "agent").messages
    # Unordered: the two can share a second, and then the random author keys decide.
    assert sorted(m.kind for m in thread) == ["ask", "reply"] and len(daemon.launches) == 1
    status = b.status(room)
    assert set(status) == {
        "enabled", "mode", "payer", "runners", "contributing", "thread_pct",
        "last_compact", "last_clear", "last_error", "asks",
    }  # fmt: skip
    assert status["asks"] == [] and status["runners"] == [cluster["a"].signer.pub]
    b.compact(room)
    a.clear(room)
    settle_until(cluster, lambda: b.status(room)["last_clear"] is not None)
    status = b.status(room)
    assert status["last_clear"]["by"] == cluster["a"].signer.pub and status["last_compact"] is None


def test_stop_is_own_only_and_info_words(cluster):
    room = cluster.room_id
    a, _ = agent_on(cluster, "a", FakeSessions(time.time))
    b, b_chat = agent_on(cluster, "b", FakeSessions(time.time))
    value = {"runs_on": "owner", "member": None, "include": [], "exclude": []}
    change_setting(admin_deps(a._context), room, "payer", value)
    cluster.settle()
    cluster["a"].engine.register_rpc("agent_offer", a.offers.handle, "read_only_agent")
    a.publish(room)
    for command in ("/compact", "/clear", "/model x", "/stop", "/context", "/cost", "/help"):
        with pytest.raises(AgentRefused, match="That is a command, not something to ask."):
            b.ask(room, command)
    with pytest.raises(AgentRefused, match="You have no ask to stop."):
        stop_asks(b, room, None)
    with pytest.raises(AgentRefused, match="You can only stop your own asks."):
        stop_asks(b, room, "0" * 64)
    b.ask(room, "what changed?")
    ((ask),) = [m.hash for m in b_chat.thread(room, "agent").messages]
    assert stop_asks(b, room, None) == {"stopped": [ask]}
    with pytest.raises(AgentRefused, match="You have no ask to stop."):
        stop_asks(b, room, ask)
    assert b.status(room)["asks"] == []
    assert info(a, room, "context") == {"text": "No run on this PC yet."}
    a.runner(room).state.note(thread_pct=42)
    assert info(a, room, "context")["text"] == (
        "The last run on this PC used 42% of the room history it can take."
        " Use /compact to shrink it."
    )
    assert info(a, room, "cost")["text"] == (
        "This PC's room agent has cost $1.23 here: $0.80 for your asks,"
        " $0.43 for other members (12 runs)."
    )


@pytest.mark.parametrize("how", ["done", "stop", "timeout"])
def test_read_only_run_cleans_up(cluster, monkeypatch, how):
    monkeypatch.setattr(read_only, "POLL_S", 0)
    daemon = FakeSessions(time.time, duration=0 if how == "done" else 3600)
    agent, _ = agent_on(cluster, "a", daemon)
    stop = threading.Event()
    if how == "stop":
        stop.set()
    ticks = iter(range(0, 10_000, 100))
    clock = (lambda: next(ticks)) if how == "timeout" else time.monotonic
    port = agent.runner(cluster.room_id).port
    request = read_only.ReadOnlyRequest(
        cluster["a"].signer.pub, "read it", {"notes.md": "text"}, stop, 60
    )

    def run():
        state = agent.runner(cluster.room_id).state
        return read_only.run_read_only((port, state), daemon, request, clock)

    if how == "done":
        assert run().startswith("answer of ")
    else:
        with pytest.raises(AgentUnavailable):
            run()
    assert daemon.live() == []
    (spec,) = daemon.launches
    assert not spec.folder.exists()
