"""The adopt op end to end: a fake live session is in the tree, takes messages, streams replies.

The live session is a fake registry entry for the test's own process, a fake
inbox and a transcript the test appends to, under a fake CLAUDE_CONFIG_DIR.
"""

import asyncio
import time
from pathlib import Path

import pytest
from support.live_claude import UNUSED_INBOX, LiveEntry, append_reply, fake_inbox
from support.transcripts import write_transcript

from claude_sessions.daemon.adopt import ADOPTED_NOTICE
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio

WAIT_S = 5.0
POLL_S = 0.05


async def _wait_until(condition) -> None:
    """Poll condition() until true; fail after WAIT_S."""
    deadline = time.monotonic() + WAIT_S
    while not condition():
        if time.monotonic() > deadline:
            pytest.fail("timed out")
        await asyncio.sleep(POLL_S)


async def _next_message(stream) -> dict:
    """The next "message" event on the stream."""
    while True:
        event = await asyncio.wait_for(anext(stream), WAIT_S)
        if event.get("type") == "message":
            return event


async def test_an_adopted_session_is_in_the_tree_takes_messages_and_streams_replies(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    async with fake_inbox() as inbox:
        entry = LiveEntry(short_tmp / "sessions", repo, inbox.address).write()
        transcript = write_transcript(short_tmp, repo, entry.session_id, "earlier work")
        stream = daemon.subscribe("console")
        try:
            agent = await daemon.call("adopt", pid=entry.pid)
            tree = await daemon.call("tree")
            assert [(m["id"], m["role"], m["name"]) for m in tree["managers"]] == [
                (agent["id"], "adopted", entry.name)
            ]
            await _wait_until(lambda: len(inbox.frames()) == 2)
            assert inbox.frames()[1]["message"]["content"] == ADOPTED_NOTICE

            # The live session runs its turn: busy, one reply block, then idle.
            entry.status = "busy"
            entry.write()
            append_reply(transcript, "Working on the parser.", "msg-1")
            message = await _next_message(stream)
            entry.status = "idle"
            entry.write()
            status = await daemon.wait_for_state(agent["id"], "idle")
        finally:
            await stream.aclose()

        # History from before the adoption ("ok") isn't replayed.
        assert message["text"] == "Working on the parser."
        assert status["last_texts"] == ["Working on the parser."]
        await daemon.call("send", id=agent["id"], prompt="Next, the tests.")
        await _wait_until(lambda: len(inbox.frames()) == 4)
        assert inbox.frames()[3]["message"]["content"] == "Next, the tests."


async def test_adopt_refuses_a_session_outside_the_repo_roots(
    fake_adapter_daemon, short_tmp: Path, monkeypatch
) -> None:
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    outside = short_tmp / "elsewhere"  # The daemon's only root is its tmp_path.
    outside.mkdir()
    entry = LiveEntry(short_tmp / "sessions", outside, UNUSED_INBOX).write()

    with pytest.raises(DaemonRequestError, match="outside"):
        await fake_adapter_daemon.call("adopt", claude_session_id=entry.session_id)
    assert (await fake_adapter_daemon.call("tree"))["managers"] == []


async def test_adopting_again_is_refused_while_live_and_keeps_the_id_after_a_stop(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    await daemon.run_context()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    async with fake_inbox() as inbox:
        entry = LiveEntry(short_tmp / "sessions", repo, inbox.address).write()
        write_transcript(short_tmp, repo, entry.session_id, "earlier work")
        agent = await daemon.call("adopt", pid=entry.pid)
        await _wait_until(lambda: len(inbox.frames()) == 2)

        with pytest.raises(DaemonRequestError, match="already agent"):
            await daemon.call("adopt", claude_session_id=entry.session_id)
        # Regression: a peer can't compact or clear, so both are refused before anything
        # is queued or sent, and the agent isn't put in error.
        for op in ("compact", "clear"):
            with pytest.raises(DaemonRequestError, match="open in VS Code"):
                await daemon.call(op, id=agent["id"])
        status = await daemon.call("status", id=agent["id"])
        assert (status["state"], status["queued_count"], status["error"]) == ("working", 0, None)
        assert len(inbox.frames()) == 2

        await daemon.call("stop", id=agent["id"])
        again = await daemon.call("adopt", pid=entry.pid)

    assert again["id"] == agent["id"]


async def test_resume_refuses_a_session_open_elsewhere(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    manager = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.call("stop", id=manager["id"])
    # The same Claude session is now open in VS Code (the registry shows it live).
    LiveEntry(
        short_tmp / "sessions", repo, UNUSED_INBOX, session_id=manager["claude_session_id"]
    ).write()

    with pytest.raises(DaemonRequestError, match="open in VS Code or a terminal"):
        await daemon.call("resume", session=manager["id"], prompt="go on")
    assert (await daemon.call("status", id=manager["id"]))["state"] == "stopped"
