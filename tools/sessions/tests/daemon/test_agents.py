"""Agent roles and the tree over IPC: ensure_main, managers (create/update/remove), one main."""

import asyncio
from pathlib import Path

import pytest
from support.records import make_record

from claude_sessions.daemon import SessionError
from claude_sessions.daemon.session import AgentRole, SessionStore
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.ipc.ops import AgentRequest

pytestmark = pytest.mark.asyncio

CLOCK_TICK_S = 0.05
UNMANAGED_ID = "99999999-9999-4999-8999-999999999999"


async def test_the_tree_shows_main_then_its_managers(daemon, repo: Path) -> None:
    sub = repo / "web"
    sub.mkdir()
    main = await daemon.call("ensure_main", repo=str(repo))
    first = await daemon.call("create_manager", repo=str(repo), prompt="a", name="Fix login")
    second = await daemon.call("create_manager", repo=str(repo), prompt="b", cwd=str(sub))
    # Distinct interaction times (the clock ticks about every 16 ms), oldest first.
    for agent in (first, second):
        await asyncio.sleep(CLOCK_TICK_S)
        await daemon.call("note_interaction", id=agent["id"])
    await asyncio.sleep(CLOCK_TICK_S)
    daemon.transcript_cwds[UNMANAGED_ID] = repo
    adopted = await daemon.call("resume", session=UNMANAGED_ID, prompt="c")
    await daemon.call("update_agent", id=second["id"], current_task="Port the tests")

    tree = await daemon.call("tree")

    assert (tree["main"]["id"], tree["main"]["role"]) == (main["id"], "main")
    nodes = tree["managers"]
    # Newest interaction first: the resume stamped the adopted one last.
    assert [n["id"] for n in nodes] == [adopted["id"], second["id"], first["id"]]
    assert [n["role"] for n in nodes] == ["adopted", "manager", "manager"]
    assert [n["parent"] for n in nodes[1:]] == [main["id"], main["id"]]
    assert nodes[2]["name"] == "Fix login"
    # A manager in a subfolder still shows its repo's name.
    assert (nodes[1]["repo"], nodes[1]["repo_path"]) == ("Demo", str(sub))
    assert nodes[1]["current_task"] == "Port the tests"
    assert daemon.factory.clients[2].options.cwd == str(sub)


async def test_remove_agent_forgets_a_manager_but_never_main(daemon, repo: Path) -> None:
    main = await daemon.call("ensure_main", repo=str(repo))
    manager = await daemon.call("create_manager", repo=str(repo), prompt="a")

    await daemon.call("remove_agent", id=manager["id"])

    assert (await daemon.call("tree"))["managers"] == []
    with pytest.raises(DaemonRequestError, match="can't be removed"):
        await daemon.call("remove_agent", id=main["id"])
    with pytest.raises(DaemonRequestError, match="changes one or more"):
        await daemon.call("update_agent", id=main["id"])


async def test_only_a_managers_turn_gets_a_finished_note(daemon, repo: Path) -> None:
    # Main's reply is already spoken by the voice relay; a note would say it twice.
    main = await daemon.call("ensure_main", repo=str(repo), prompt="hi main")
    manager = await daemon.call("create_manager", repo=str(repo), prompt="hi manager")
    await daemon.wait_for_state(main["id"], "idle")
    await daemon.wait_for_state(manager["id"], "idle")

    notes = await daemon.drain_notes()

    assert [note for note in notes if "session finished" in note] == [
        "Demo session finished: echo: hi manager"
    ]


async def test_there_is_never_more_than_one_main(daemon, repo: Path) -> None:
    first = await daemon.call("ensure_main", repo=str(repo))
    again = await daemon.call("ensure_main", repo=str(repo), prompt="hello")
    assert again["id"] == first["id"] and len(daemon.factory.clients) == 1
    # Idle first, so the old daemon's sessions don't save over the file written below.
    await daemon.wait_for_state(first["id"], "idle")

    # A file holding two mains (hand-edited or merged) loads with only the newest as main.
    store = SessionStore(daemon.records_file)
    store.save([make_record(1, role=AgentRole.MAIN), make_record(2, role=AgentRole.MAIN)])
    await daemon.crash_and_restart()

    tree = await daemon.call("tree")
    assert tree["main"]["id"] == make_record(2).id
    assert [node["id"] for node in tree["managers"]] == [make_record(1).id]


async def test_a_worktree_outside_the_repo_roots_is_refused_even_with_a_cwd(
    daemon, repo: Path, short_tmp: Path
) -> None:
    # worktree isn't an op argument (d05 sets it), so this goes to the manager directly.
    request = AgentRequest(str(repo), "x", cwd=str(repo), worktree=str(short_tmp))

    with pytest.raises(SessionError, match="outside the repo roots"):
        await daemon.manager.create_manager(request)

    assert daemon.factory.clients == []
