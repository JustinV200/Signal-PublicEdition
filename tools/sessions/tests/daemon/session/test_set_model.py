"""set_model tells the tree at once, and says nothing to the owner."""

from pathlib import Path

import pytest

from claude_sessions.daemon.session import SwitchNote

pytestmark = pytest.mark.asyncio


async def idle_main(daemon, repo: Path) -> str:
    main = await daemon.call("ensure_main", repo=str(repo))
    await daemon.wait_for_state(main["id"], "idle")
    return main["id"]


async def test_set_model_publishes_state(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)

    subscription = daemon.bus.subscribe("test")
    await daemon.manager.session(agent).set_model("opus", why="Because.")
    event = await anext(aiter(subscription))
    subscription.close()

    assert (event["type"], event["agent"], event["state"]) == ("state", agent, "idle")
    assert (await daemon.call("tree"))["main"]["model_why"] == "Because."


async def test_set_model_sends_no_finished_note(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)
    before = len(await daemon.drain_notes())

    await daemon.manager.session(agent).set_model("opus")

    assert len(await daemon.drain_notes()) == before


async def test_set_model_clears_stale_switch_line(daemon, repo: Path) -> None:
    agent = await idle_main(daemon, repo)
    session = daemon.manager.session(agent)
    session.switch_note = SwitchNote("warm, local", "failed", "It keeps Sonnet.")

    await session.set_model("opus")

    assert (await daemon.call("tree"))["main"]["model_switch"] is None
