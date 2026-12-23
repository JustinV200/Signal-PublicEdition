"""A manager says it needs the owner: it stays said until they answer, over restarts and past
auto-close and the record cap, and main hears it once, in the daemon's words."""

import json
import logging
import time
from pathlib import Path

import pytest
from support.marked import ROOM, mark_of, saved, start_main, start_manager
from support.records import make_record

from claude_sessions.daemon.auto_close import AutoCloser
from claude_sessions.daemon.session import SessionState, SessionStore
from claude_sessions.daemon.session.private.job import PrivateJob
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

LINE = "[Signal] Manager {} says it needs the owner. Tell them to open it on the console."


def _lines(daemon) -> list[str]:
    """Every "needs the owner" line main was sent."""
    prompts = [p for session in daemon.adapter.sessions for p in session.prompts]
    return [p for p in prompts if "says it needs the owner" in p]


async def _raise(daemon, agent_id: str, **args) -> None:
    args = {"sender": agent_id, "needs_owner": True, **args}
    await daemon.call("report_progress", id=agent_id, pct=10, **args)


async def _flag(daemon, agent_id: str) -> str | None:
    return (await daemon.call("status", id=agent_id))["needs_owner_at"]


async def test_it_is_set_once_and_cleared(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    agent = await start_manager(daemon, repo)
    events: list[dict] = []
    daemon.manager.add_bus_observer(events.append)

    await _raise(daemon, agent)
    first = await _flag(daemon, agent)
    await _raise(daemon, agent)
    assert first < (await daemon.call("tree"))["managers"][0]["needs_owner_at"]
    await daemon.wait_for_state(main, "idle")
    assert _lines(daemon) == [LINE.format(agent)]

    # Nobody but the owner or the agent itself clears it.
    for args in ({"sender": main}, {"sender": "scheduler"}, {"prompt": "[Signal wait] fired"}):
        await daemon.call("send", **{"id": agent, "prompt": "hi", **args})
        await daemon.wait_for_state(agent, "idle")
    await daemon.call("report_progress", id=agent, pct=20, sender=main)
    assert await _flag(daemon, agent) is not None

    await daemon.manager.stop_all()
    await daemon.crash_and_restart()
    assert await _flag(daemon, agent) is not None
    daemon.manager.add_bus_observer(events.append)
    await daemon.call("ensure_main", repo=str(repo))
    await daemon.call("resume", session=agent, prompt="[Signal wait] fired")
    await daemon.wait_for_state(agent, "idle")
    await _raise(daemon, agent)  # The daemon forgot it told main.
    await daemon.until(lambda: len(_lines(daemon)) == 2)  # Once more after the restart.

    await daemon.call("report_progress", id=agent, pct=30, sender=agent)
    assert await _flag(daemon, agent) is None
    await _raise(daemon, agent)
    await daemon.until(lambda: len(_lines(daemon)) == 3)  # A new raise after a clear.
    await daemon.call("send", id=agent, prompt="here you go")
    assert await _flag(daemon, agent) is None
    notes = [e for e in events if "needs_owner_at" in e]
    assert [n["text"] for n in notes][-2:] == ["Needs the owner.", "No longer needs the owner."]
    assert notes[-1]["needs_owner_at"] is None and notes[-2]["needs_owner_at"]


async def test_a_main_that_isnt_running_is_told_later(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    agent = await start_manager(daemon, repo)
    await daemon.call("stop", id=main)

    await _raise(daemon, agent)
    assert _lines(daemon) == []

    await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main, "idle")
    await _raise(daemon, agent)
    await daemon.until(lambda: len(_lines(daemon)) == 1)


@pytest.mark.parametrize("state", ["running", "stopped", "finished"])
async def test_done_clears_it(fake_adapter_daemon, repo: Path, state: str) -> None:
    daemon = fake_adapter_daemon
    agent = await start_manager(daemon, repo)
    await _raise(daemon, agent)
    if state == "stopped":
        await daemon.call("stop", id=agent)
    if state == "finished":
        await daemon.call("report_progress", id=agent, pct=100, sender=agent, needs_owner=True)
    drawn = await _flag(daemon, agent)
    turns = sum(len(s.prompts) for s in daemon.adapter.sessions)
    events: list[dict] = []
    daemon.manager.add_bus_observer(events.append)

    await daemon.call("note_interaction", id=agent)
    with pytest.raises(DaemonRequestError, match="Only the owner"):
        await daemon.call("note_interaction", id=agent, is_answered=True, sender=agent)
    assert await _flag(daemon, agent) == drawn
    await _raise(daemon, agent)  # Raised again after the page was drawn.
    stale = await daemon.call("note_interaction", id=agent, is_answered=True, needs_owner_at=drawn)
    assert stale == {"id": agent, "noted": False} and await _flag(daemon, agent)
    for _ in range(2):
        done = await daemon.call(
            "note_interaction",
            id=agent,
            is_answered=True,
            needs_owner_at=await _flag(daemon, agent) or drawn,
        )
        assert done == {"id": agent, "noted": True}

    assert await _flag(daemon, agent) is None and agent not in saved(daemon)["needs_owner"]
    assert events[-1]["text"] == "No longer needs the owner."
    assert sum(len(s.prompts) for s in daemon.adapter.sessions) == turns


async def test_no_close_path_takes_a_flagged_manager(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    agent = await start_manager(daemon, repo)
    now = [1000.0]

    async def flagged_while_waiting() -> dict:
        await _raise(daemon, agent)
        return {}

    async def no_brief(argv: list[str]) -> None:
        pytest.fail("it closed")

    closer = AutoCloser(daemon.manager, lambda: now[0], flagged_while_waiting, no_brief)
    await closer.tick(3600.0)
    now[0] += 3601

    assert await closer.tick(3600.0) == []
    (node,) = (await daemon.call("tree"))["managers"]
    assert node["activity"] == "active"


@pytest.mark.parametrize("now", ["absent", "empty", "set"])
async def test_the_flags_earlier_name_is_still_read(tmp_path: Path, caplog, now: str) -> None:
    public, private = make_record(1), make_record(2)
    private.private = PrivateJob(("shell",), first_prompt="x", waiting_for="waiting")
    public.needs_owner_at = private.needs_owner_at = 5.0
    files = tmp_path / "agents.json", tmp_path / "private-agents.json"
    SessionStore(*files).save([public, private])

    # As an earlier version wrote them, with or without the name of now beside it.
    data, own = (json.loads(path.read_text(encoding="utf-8")) for path in files)
    (entry,) = own["agents"]
    data["needs_alex"] = data.pop("needs_owner")
    entry["needs_alex_at"] = entry.pop("needs_owner_at")
    if now != "absent":
        data["needs_owner"] = {} if now == "empty" else {public.id: 7.0}
        entry["needs_owner_at"] = None if now == "empty" else 7.0
    for path, content in zip(files, (data, own), strict=True):
        path.write_text(json.dumps(content), encoding="utf-8")

    store = SessionStore(*files)
    loaded = store.load()

    expected = {"absent": 5.0, "empty": None, "set": 7.0}[now]
    assert [record.needs_owner_at for record in loaded] == [expected, expected]
    # Read under its earlier name is no loss: no copy, no warning.
    if now == "absent":
        assert not list(tmp_path.glob("*.before-*")) and not caplog.records
    store.save(loaded)
    assert all("needs_alex" not in path.read_text(encoding="utf-8") for path in files)


@pytest.mark.parametrize("value", [["junk"], "text", True, -1.0, 1e11, 10**400])
async def test_odd_saved_flags(fake_adapter_daemon, repo: Path, value: object) -> None:
    daemon = fake_adapter_daemon
    agent = await start_manager(daemon, repo)
    await daemon.manager.stop_all()
    data = saved(daemon)
    data["needs_owner"] = value if isinstance(value, list) else {agent: value}
    daemon.records_file.write_text(json.dumps(data), encoding="utf-8")

    await daemon.crash_and_restart()

    flag = await _flag(daemon, agent)
    assert (flag is None) is isinstance(value, list)
    if flag is not None:
        assert flag[:10] == time.strftime("%Y-%m-%d")
    assert (await daemon.call("tree"))["managers"] and await daemon.call("list")


async def test_flagged_records_outlast_the_ordinary_cap(tmp_path: Path, caplog) -> None:
    store = SessionStore(tmp_path / "agents.json")
    flagged = [make_record(i) for i in range(101)]
    newer = [make_record(i) for i in range(101, 250)]
    for record in flagged:
        record.needs_owner_at = 1.0
        record.state = SessionState.STOPPED

    with caplog.at_level(logging.WARNING):
        store.save([*flagged, *newer])
        store.save([*flagged, *newer])

    kept = {record.id for record in store.load()}
    assert {r.id for r in flagged[1:]} <= kept and flagged[0].id not in kept
    assert caplog.text.count(f"Agent {flagged[0].id} said it needs the owner") == 1


async def test_a_marked_manager_reaches_main_without_its_text(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    main = await start_main(daemon, repo)
    agent = await start_manager(daemon, repo, room_text=ROOM)

    await _raise(daemon, agent, next="ROOMTEXT")

    await daemon.wait_for_state(main, "idle")
    assert daemon.adapter.sessions[0].prompts[-1] == LINE.format(agent)
    assert await mark_of(daemon, main) is None
    tree = await daemon.call("tree", sender=main)
    assert tree["managers"][0]["needs_owner_at"] and "ROOMTEXT" not in json.dumps(tree)
