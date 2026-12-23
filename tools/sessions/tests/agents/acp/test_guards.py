"""AcpSession's guards, one test each: refusals, the gate, clear, close and reused call ids."""

from pathlib import Path

import pytest
from support.acp_harness import Run, only_new_processes

from claude_sessions.agents import agent_process
from claude_sessions.agents.acp import watch
from claude_sessions.agents.acp.turn import REFUSED_PROMPT
from claude_sessions.agents.events import SessionIdentified, ToolUse
from claude_sessions.agents.jsonrpc import JsonRpcPeer
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import kill_marked

pytestmark = pytest.mark.asyncio


@pytest.fixture(autouse=True)
def _own_processes(monkeypatch):
    only_new_processes(monkeypatch)


class _Refusing:
    async def allows(self, tool_call):
        return False


class _Broken:
    async def allows(self, tool_call):
        raise RuntimeError("the gate broke")


async def test_an_answerer_that_raises_refuses(tmp_path: Path):
    async with Run(tmp_path) as run:
        run.session._chat.answerer = _Broken()
        end = await run.turn([{"ask": [{}]}], [])
        assert (end.is_error, run.outcomes(), run.prompts()[1]) == (False, ["no"], REFUSED_PROMPT)


async def test_a_close_that_overtakes_the_spawn_stops_the_process(tmp_path: Path, monkeypatch):
    run = Run(tmp_path)
    spawn = JsonRpcPeer.start

    async def close_then_spawn(peer):
        await run.session.close()
        await spawn(peer)

    monkeypatch.setattr(JsonRpcPeer, "start", close_then_spawn)
    try:
        with pytest.raises(SessionError, match="closed while it started"):
            await run.session.start()
        assert run.session._chat.peer._process.returncode is not None
    finally:
        kill_marked({run.agent_id})


async def test_nothing_is_allowed_between_two_prompts(tmp_path: Path, monkeypatch):
    async with Run(tmp_path, answer=True) as run:
        chat, replies = run.session._chat, []

        async def ask_in_the_gap():
            params = {"sessionId": chat.session_id, "toolCall": {"title": "Bash"}}
            params["options"] = [
                {"optionId": "once", "kind": "allow_once"},
                {"optionId": "no", "kind": "reject_once"},
            ]
            replies.append(await chat.on_request("session/request_permission", params, 99))

        monkeypatch.setattr(chat.watch, "settle", ask_in_the_gap)
        await run.turn([])
        assert replies == [{"outcome": {"outcome": "selected", "optionId": "no"}}]
        assert run.cards == []


async def test_a_new_permission_mode_reaches_the_gate(tmp_path: Path, monkeypatch):
    async with Run(tmp_path, answer=True) as run:
        profile = run.session._profile
        allowing = profile.answerer

        def by_mode(spec, *gate):
            return _Refusing() if spec.permission_mode == "plan" else allowing(spec, *gate)

        monkeypatch.setattr(profile, "answerer", by_mode)
        await run.session.set_permission_mode("plan")
        await run.turn([{"ask": [{}]}], [])
        assert (run.outcomes(), run.cards) == (["no"], [])


async def test_clear_stops_the_old_conversations_commands(tmp_path: Path, monkeypatch):
    stopped = []
    monkeypatch.setattr(watch, "stop_command", lambda pid, _: stopped.append(pid) or True)
    async with Run(tmp_path) as run:
        await run.turn([{"overrun": "marked"}], [])
        assert len(stopped) == 1
        await run.session.clear()
        await run.turn_end(2)
        assert stopped == [stopped[0]] * 2


async def test_a_clear_that_cannot_set_the_model_keeps_the_conversation(tmp_path: Path):
    async with Run(tmp_path, start={"refuse": ["session/set_config_option"]}) as run:
        first = await run.turn([])
        run.session._model = "other"  # As after a live switch.
        await run.session.clear()
        cleared = await run.turn_end(2)
        assert cleared.is_error and "conversation is unchanged" in cleared.error_detail
        assert cleared.session_id == first.session_id
        assert len([e for e in run.events if isinstance(e, SessionIdentified)]) == 1
        await run.turn([])
        last = [m for m in run.received() if m.get("method") == "session/prompt"][-1]
        assert last["params"]["sessionId"] == first.session_id


async def test_a_second_close_tries_a_failed_kill_again(tmp_path: Path, monkeypatch):
    results, kills = [False], []

    def kill(ids):
        kills.append(ids)
        return results.pop() if results else kill_marked(ids)

    monkeypatch.setattr(agent_process, "kill_marked", kill)
    async with Run(tmp_path) as run:
        with pytest.raises(SessionError, match="still alive"):
            await run.session.close()
        await run.session.close()
        assert len(kills) == 2 and run.left() == []


async def test_a_call_id_used_again_is_shown_again(tmp_path: Path):
    async with Run(tmp_path) as run:
        await run.turn([{"tool": "c1"}])
        await run.turn([{"tool": "c1"}])
        assert [e.tool_use_id for e in run.events if isinstance(e, ToolUse)] == ["c1", "c1"]
