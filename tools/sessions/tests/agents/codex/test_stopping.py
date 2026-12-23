"""A Stop or a clear ends the thread's running commands, or Codex is closed."""

import asyncio
from pathlib import Path

import pytest
from support.codex_harness import do

from claude_sessions.agents.codex.words import (
    CLEARED_BEFORE_STOP,
    INTERRUPTED,
    NOT_CLEANED,
    TOO_SLOW,
)
from claude_sessions.agents.events import AssistantText, SessionIdentified
from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import marked_processes

pytestmark = pytest.mark.asyncio

CLEAN = "thread/backgroundTerminals/clean"


async def _stop_a_turn(codex) -> None:
    await codex.session.send(do({"cancel": True}))
    await codex.until(lambda: codex.received("turn/start"))
    await asyncio.sleep(0.2)
    await codex.session.interrupt()


async def test_not_idle_until_the_commands_are_stopped(make_codex):
    codex = make_codex(wait=[CLEAN])
    await codex.start()
    await _stop_a_turn(codex)
    await codex.until(lambda: codex.received(CLEAN))
    await asyncio.sleep(0.2)
    assert not codex.ends()
    with pytest.raises(SessionError, match="A turn is already running"):
        await codex.session.send("again")
    Path(f"{codex.log}.go").touch()
    assert (await codex.ended()).error_detail == INTERRUPTED
    thread = codex.of(SessionIdentified)[0].session_id
    assert codex.received(CLEAN) == [{"threadId": thread}]
    assert not (await codex.turn({"say": "ok"})).is_error


@pytest.mark.parametrize("fault", ["refused", "hung"])
async def test_failed_cleanup_closes_codex_and_says_so(make_codex, fault):
    settings = {"clean_error": "no"} if fault == "refused" else {"wait": [CLEAN]}
    codex = make_codex(control_timeout_s=2, **settings)
    await codex.start()
    await _stop_a_turn(codex)
    assert (await codex.ended()).error_detail == NOT_CLEANED
    await codex.until(lambda: not marked_processes({codex.agent_id}))
    await codex.until(lambda: codex.error is not None)
    assert str(codex.error) == NOT_CLEANED
    with pytest.raises(SessionError):
        await codex.session.send("again")


async def test_clear_stops_the_old_threads_commands(codex):
    old = codex.of(SessionIdentified)[0].session_id
    await codex.session.clear()
    assert not (await codex.ended()).is_error
    assert codex.received(CLEAN) == [{"threadId": old}]


async def test_clear_that_cannot_stop_them_opens_no_thread(make_codex):
    codex = make_codex(clean_error="no")
    await codex.start()
    await codex.session.clear()
    assert (await codex.ended()).error_detail == NOT_CLEANED
    assert len(codex.received("thread/start")) == 1
    await codex.until(lambda: not marked_processes({codex.agent_id}))


async def test_stop_too_late_for_a_clear_says_what_happened(make_codex):
    codex = make_codex(wait=["thread/start"])
    go = Path(f"{codex.log}.go")
    go.touch()
    await codex.start()
    go.unlink()
    await codex.session.clear()
    await codex.until(lambda: len(codex.received("thread/start")) == 2)
    await codex.session.interrupt()
    go.touch()
    ended = await codex.ended()
    assert not ended.is_error
    assert [e.text for e in codex.of(AssistantText)] == [CLEARED_BEFORE_STOP]
    assert ended.session_id == codex.of(SessionIdentified)[-1].session_id


async def test_hung_status_gives_up(make_codex):
    codex = make_codex(wait=["account/read"], status_timeout_s=0.5)
    async with asyncio.timeout(10):
        status = await codex.adapter.status()
    assert status == (None, (), TOO_SLOW)


async def test_an_unexpected_cleanup_error_still_ends_the_turn(codex, monkeypatch):
    async def broken() -> None:
        raise KeyError("odd reply")

    monkeypatch.setattr(codex.session._chat, "stop_commands", broken)
    await _stop_a_turn(codex)
    assert "KeyError" in (await codex.ended()).error_detail
    await codex.until(lambda: not marked_processes({codex.agent_id}))


async def test_a_status_look_that_hangs_at_its_start_is_answered(make_codex, monkeypatch):
    async def never(peer) -> None:
        await asyncio.sleep(3600)

    monkeypatch.setattr(JsonRpcPeer, "start", never)
    codex = make_codex(status_timeout_s=0.2)
    async with asyncio.timeout(5):
        assert await codex.adapter.status() == (None, (), TOO_SLOW)
