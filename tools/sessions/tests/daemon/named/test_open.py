"""open_named: one stopped agent per setup, made or found, and what refuses it."""

import asyncio
import json

import pytest
from support.marked import ROOM, start_main
from support.named import NAME, SETUP_ID, setup_entry, write_setups

from claude_sessions.daemon.session.named_launch import UNREADABLE_WORDS
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


async def test_opening_makes_one_stopped_agent_and_starts_nothing(rig) -> None:
    rig.set_up(model="sonnet")
    opened = await rig.open()

    assert opened == {
        "agent": rig.agent,
        "name": NAME,
        "state": "stopped",
        "model_label": "Sonnet",
        "is_local": False,
    }
    assert rig.processes == []
    record = rig.record
    assert (record.role.value, record.name, record.model) == ("manager", NAME, "sonnet")
    assert (record.named, record.repo_path) == (SETUP_ID, str(rig.repo))
    saved = json.loads(rig.daemon.records_file.read_text(encoding="utf-8"))
    assert saved["named"] == {rig.agent: SETUP_ID}
    (node,) = (await rig.daemon.call("tree"))["managers"]
    assert node["named"] == SETUP_ID


async def test_opening_again_or_five_at_once_finds_the_same_one(rig) -> None:
    opened = await asyncio.gather(
        *(rig.daemon.call("open_named", name=name) for name in (NAME, "desk", " DESK ", NAME, NAME))
    )
    assert len({one["agent"] for one in opened}) == 1
    assert len(rig.daemon.manager.all_sessions()) == 1

    # The owner renamed it, and an agent renamed the record: the owner's name wins.
    rig.set_up(name="Front desk")
    again = await rig.daemon.call("open_named", name="Front desk")
    assert again["agent"] == opened[0]["agent"]
    assert rig.daemon.manager.session(again["agent"]).record.name == "Front desk"


async def test_a_main_becomes_its_parent_and_a_marked_one_marks_it(rig, repo) -> None:
    main = await start_main(rig.daemon, repo)
    await rig.open()
    assert (rig.record.parent, rig.record.room_mark) == (main, None)

    await rig.daemon.call("send", id=main, prompt="room words", room_text=ROOM)
    await rig.daemon.wait_for_state(main, "idle")
    write_setups(rig.file, setup_entry("Other", "11111111", repo=str(repo)))
    other = await rig.daemon.call("open_named", name="Other")
    assert rig.daemon.manager.session(other["agent"]).record.room_mark is not None


async def test_refusals_change_nothing(rig, tmp_path) -> None:
    call = rig.daemon.call
    assert (await call("open_named", name="Nobody"))["refused"] == "not_set_up"
    for op, args in (("named_models", {}), ("stop_named", {}), ("switch_named", {"model": "opus"})):
        assert (await call(op, name="Nobody", **args))["refused"] == "not_set_up"
        refused = await call(op, name=NAME, **args)
        assert (refused["refused"], refused["error"]) == (
            "not_opened",
            f'"{NAME}" hasn\'t been opened yet. Open it first.',
        )
    for op, args in (("open_named", {}), ("stop_named", {}), ("switch_named", {"model": "opus"}),
                     ("named_models", {})):  # fmt: skip
        with pytest.raises(DaemonRequestError, match="Only the owner"):
            await call(op, name=NAME, sender="s-00000001", **args)

    rig.set_up(repo=str(tmp_path.parent))  # Outside the folders agents may use.
    with pytest.raises(DaemonRequestError):
        await rig.open()
    rig.set_up(model="local/nowhere?")
    with pytest.raises(DaemonRequestError):
        await rig.open()
    rig.damage()
    with pytest.raises(DaemonRequestError, match="can restore the last good copy"):
        await rig.open()
    assert rig.daemon.manager.all_sessions() == []


async def test_only_the_owner_can_close_or_clear_it(rig) -> None:
    await rig.open()
    for op in ("remove_agent", "clear"):
        with pytest.raises(DaemonRequestError, match="The owner set this manager up"):
            await rig.daemon.call(op, id=rig.agent, sender="s-00000001")

    await rig.daemon.call("remove_agent", id=rig.agent)
    assert rig.daemon.manager.all_sessions() == []
    first = rig.agent
    assert (await rig.open())["agent"] != first


async def test_a_damaged_file_starts_nothing_and_leaves_a_live_one_running(rig) -> None:
    await rig.open()
    rig.damage()
    with pytest.raises(DaemonRequestError, match=UNREADABLE_WORDS[:40]):
        await rig.send("hello")
    assert rig.processes == [] and rig.record.state.value == "stopped"

    rig.set_up()
    await rig.talk("one")
    rig.damage()
    await rig.talk("two")
    result = await rig.daemon.call("reload_tools")
    assert [failure["id"] for failure in result["failed"]] == [rig.agent]
    with pytest.raises(DaemonRequestError):
        await rig.daemon.call("restart", id=rig.agent)
    with pytest.raises(DaemonRequestError):
        await rig.switch("local/warm")
    await rig.talk("three")

    (process,) = rig.processes
    assert process.prompts == ["one", "two", "three"] and not process.is_gone
