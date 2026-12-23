"""Context management end to end over the fake adapter: compactions, notes, clears and the tree."""

import asyncio
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from support.fakes import fake_reply

from claude_sessions.agents import AgentEvent, AssistantText, Compacted, ContextUsage, TurnEnded
from claude_sessions.daemon import SessionError
from claude_sessions.daemon.context import HANDOFF_REQUEST, handoff_path

pytestmark = pytest.mark.asyncio

WINDOW = 100_000
FULL_TOKENS = 65_000  # 65%: over a manager's 60%.
LOW_TOKENS = 10_000
# The prompts whose turns fill a manager's context; everything else stays low.
FILLING_PROMPTS = {"first", "second", HANDOFF_REQUEST}
RESUME_START = "Your conversation was cleared."
WAIT_S = 5.0
POLL_S = 0.01


def _filling_reply(prompt: str, session_id: str) -> list[AgentEvent]:
    """A turn whose context ends full or low; "first" also compacts by itself mid-turn."""
    events: list[AgentEvent] = [AssistantText(f"fake: {prompt}")]
    if prompt == "first":
        events += [Compacted("auto", 90_000, 20_000), AssistantText("carried on")]
    tokens = FULL_TOKENS if prompt in FILLING_PROMPTS else LOW_TOKENS
    events += [ContextUsage(tokens, WINDOW), TurnEnded(session_id, "done", False, None, 0.1)]
    return events


async def _until(is_done: Callable[[], bool]) -> None:
    """Wait until is_done() holds; fail after WAIT_S."""
    deadline = time.monotonic() + WAIT_S
    while not is_done():
        if time.monotonic() > deadline:
            pytest.fail("timed out waiting for context management")
        await asyncio.sleep(POLL_S)


async def _last_handoff(daemon, agent_id: str) -> str:
    """The agent's last_handoff once it is set; fail after WAIT_S."""
    deadline = time.monotonic() + WAIT_S
    while not (handoff := (await daemon.call("status", id=agent_id))["last_handoff"]):
        if time.monotonic() > deadline:
            pytest.fail("last_handoff was never set")
        await asyncio.sleep(POLL_S)
    return handoff


async def test_thresholds_compact_once_per_band_and_the_third_compaction_clears(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    daemon.adapter.reply = _filling_reply
    watcher = daemon.bus.subscribe("test")
    main = await daemon.call("ensure_main", repo=str(repo), prompt="hello")
    started = await daemon.call("create_manager", repo=str(repo), prompt="first")
    agent = daemon.adapter.sessions[1]
    first_claude_id = agent.session_id

    # Turn 1 compacted by itself (1) and ended at 65%, so it is compacted once more (2).
    await _until(lambda: agent.controls == ["compact"])
    await daemon.wait_for_state(started["id"], "idle")
    await daemon.call("send", id=started["id"], prompt="second")
    # Turn 2 ends at 65% after 2 compactions: a clear. The handoff turn, also at 65%,
    # is the same band, so it adds nothing.
    await _until(lambda: agent.prompts[-1].startswith(RESUME_START))
    status = await daemon.wait_for_state(started["id"], "idle")
    watcher.close()

    assert agent.controls == ["compact", "clear"]
    assert agent.prompts[-3:-1] == ["second", HANDOFF_REQUEST]
    # Same agent and place in the tree, fresh Claude session, counters reset.
    assert (status["id"], status["parent"]) == (started["id"], main["id"])
    assert status["claude_session_id"] == agent.session_id != first_claude_id
    assert (status["compaction_count"], status["ctx_pct"]) == (0, 10.0)
    handoff = Path(status["last_handoff"])
    assert handoff.parent == daemon.state_dir / "handoffs"
    assert handoff.read_text(encoding="utf-8").startswith(f"fake: {HANDOFF_REQUEST}")
    # Every compaction is a note in the chat; the agent's own lands in the turn it filled.
    notes = [e async for e in watcher if e["type"] == "note" and e["agent"] == started["id"]]
    compacted = [note for note in notes if note["text"].startswith("Context compacted")]
    assert [note["text"] for note in compacted] == [
        "Context compacted (auto): 90,000 to 20,000 tokens",
        "Context compacted (manual): 1,000 to 100 tokens",
    ]
    assert compacted[0]["turn_id"] == started["turn_id"]


async def test_a_clear_keeps_the_agent_id_and_its_children(fake_adapter_daemon, repo: Path) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    main = await daemon.call("ensure_main", repo=str(repo), prompt="hello")
    manager = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.wait_for_state(main["id"], "idle")
    main_agent = daemon.adapter.sessions[0]
    old_claude_id = main_agent.session_id

    cleared = await daemon.call("clear", id=main["id"])
    await _until(lambda: main_agent.prompts[-1].startswith(RESUME_START))
    await daemon.wait_for_state(main["id"], "idle")
    # Set just after the clear is sent, so wait for it rather than race it.
    assert await _last_handoff(daemon, main["id"]) == cleared["handoff"]

    tree = await daemon.call("tree")
    assert tree["main"]["id"] == main["id"]
    assert tree["main"]["claude_session_id"] == main_agent.session_id != old_claude_id
    assert [(m["id"], m["parent"]) for m in tree["managers"]] == [(manager["id"], main["id"])]
    assert cleared["handoff"] in main_agent.prompts[-1]


async def test_a_failed_handoff_turn_clears_nothing_and_a_later_clear_is_accepted(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    failures_left = [1]

    def failing_handoff(prompt: str, session_id: str) -> list[AgentEvent]:
        """The first handoff turn fails; everything else gets the normal fake reply."""
        if prompt == HANDOFF_REQUEST and failures_left[0]:
            failures_left[0] -= 1
            return [TurnEnded(session_id, "", True, "overloaded", None)]
        return fake_reply(prompt, session_id)

    daemon.adapter.reply = failing_handoff
    watcher = daemon.bus.subscribe("test")
    main = await daemon.call("ensure_main", repo=str(repo), prompt="hello")
    await daemon.wait_for_state(main["id"], "idle")
    agent = daemon.adapter.sessions[0]

    cleared = await daemon.call("clear", id=main["id"])
    note = await asyncio.wait_for(_first_note(watcher, main["id"], "Couldn't clear"), WAIT_S)
    watcher.close()
    status = await daemon.call("status", id=main["id"])

    assert "didn't write a handoff" in note["text"]
    assert (agent.controls, status["last_handoff"]) == ([], None)
    assert not Path(cleared["handoff"]).exists()
    # The failed clear doesn't block the next one.
    await daemon.call("clear", id=main["id"])
    await _until(lambda: agent.controls == ["clear"])


async def test_a_lone_surrogate_in_the_handoff_still_clears(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()

    def odd_handoff(prompt: str, session_id: str) -> list[AgentEvent]:
        if prompt == HANDOFF_REQUEST:
            text = AssistantText("notes \ud800")
            return [text, TurnEnded(session_id, "done", False, None, 0.1)]
        return fake_reply(prompt, session_id)

    daemon.adapter.reply = odd_handoff
    main = await daemon.call("ensure_main", repo=str(repo), prompt="hello")
    await daemon.wait_for_state(main["id"], "idle")

    await daemon.call("clear", id=main["id"])

    handoff = Path(await _last_handoff(daemon, main["id"]))
    assert handoff.read_text(encoding="utf-8") == "notes ?\n"


@pytest.mark.parametrize("agent_id", ["../x", "..\\x", "a/b", ""])
async def test_a_handoff_doc_name_cant_leave_the_handoffs_folder(
    tmp_path: Path, agent_id: str
) -> None:
    with pytest.raises(SessionError):
        handoff_path(tmp_path, agent_id, 0.0)


async def _first_note(watcher, agent_id: str, prefix: str) -> dict:
    """The first note for agent_id whose text starts with prefix."""
    async for event in watcher:
        is_note = event["type"] == "note" and event["agent"] == agent_id
        if is_note and event["text"].startswith(prefix):
            return event
    pytest.fail(f"no {prefix!r} note")
