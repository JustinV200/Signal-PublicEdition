import os

import pytest
from support.codex_harness import SERVERS, do

from claude_sessions.agents.codex.launch import FLAGS, _agents_md, process_env
from claude_sessions.agents.events import AssistantText
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import RUN_MARKER_ENV

pytestmark = pytest.mark.asyncio


def _without(params: dict) -> dict:
    return {k: v for k, v in params.items() if k not in ("threadId", "excludeTurns")}


async def test_params_same_for_start_resume_clear(make_codex):
    first = make_codex()
    await first.start()
    await first.turn({"say": "hi"})
    await first.session.clear()
    await first.ended(1)
    started, cleared = first.received("thread/start")
    assert started == cleared

    thread_id = first.ends()[0].session_id
    await first.session.close()
    # The same folder, home, fake state and saved thread, in a new process.
    same = {"resume": thread_id, "agent_id": first.agent_id}
    state = first.adapter.home.parent
    second = make_codex(log=first.log, cwd=first.cwd, state=state, spec=same)
    await second.start()
    (resumed,) = second.received("thread/resume")
    assert _without(resumed) == started
    assert resumed["threadId"] == thread_id and resumed["excludeTurns"] is True
    assert not second.of(AssistantText)


async def test_every_mcp_server_prompts(make_codex):
    servers = SERVERS | {"brief": {"command": "/usr/bin/uv", "args": []}}
    codex = make_codex(servers=servers)
    await codex.start()
    config = codex.received("thread/start")[0]["config"]
    listed = {k: v for k, v in config.items() if k.startswith("mcp_servers.")}
    assert sorted(listed) == ["mcp_servers.brief", "mcp_servers.sessions"]
    assert all(v["default_tools_approval_mode"] == "prompt" for v in listed.values())


async def test_mcp_env_has_identity_not_marker(codex):
    env = codex.received("thread/start")[0]["config"]["mcp_servers.sessions"]["env"]
    assert env["SIGNAL_AGENT_ROLE"] == "manager"
    assert env["SIGNAL_AGENT_ID"] == codex.agent_id
    assert env["SIGNAL_BRIEF_SURFACE"] == "managed"
    assert env["A"] == "b"
    assert RUN_MARKER_ENV not in env


async def test_subagents_off(codex):
    params = codex.received("thread/start")[0]
    assert params["config"]["agents"] == {"enabled": False}
    assert params["config"]["web_search"] == "disabled"
    assert params["approvalPolicy"] == "untrusted" and params["approvalsReviewer"] == "user"
    assert params["config"]["projects"] == {params["cwd"]: {"trust_level": "untrusted"}}
    for flag in ("multi_agent", "view_image", "unified_exec_tty", "hooks", "plugins"):
        assert FLAGS[FLAGS.index(flag) - 1] == "--disable"


@pytest.mark.parametrize(
    "field,value",
    [
        ("approvalPolicy", "never"),
        ("approvalsReviewer", "auto_review"),
        ("activePermissionProfile", {"id": ":workspace"}),
        ("activePermissionProfile", None),
        ("sandbox", {"type": "workspaceWrite", "networkAccess": True}),
        ("sandbox", {"type": "dangerFullAccess"}),
        ("cwd", "/"),
        ("instructionSources", ["/home/x/AGENTS.md"]),
        ("instructionSources", None),
    ],
)
async def test_reply_mismatch_fails_start(make_codex, field, value):
    codex = make_codex(reply={field: value})
    with pytest.raises(SessionError, match=r"This Codex version \(0\.179\.0\) doesn't follow"):
        await codex.start()
    assert not codex.received("turn/start")
    with pytest.raises(SessionError):
        await codex.session.send(do({"say": "no"}))


async def test_env_is_an_allowlist(codex, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "not-a-key")
    monkeypatch.setenv("CODEX_UNSAFE", "1")
    env = process_env(codex.spec, codex.agent_id, codex.adapter.home)
    assert "OPENAI_API_KEY" not in env and "CODEX_UNSAFE" not in env
    assert env["CODEX_HOME"] == str(codex.adapter.home)
    assert env[RUN_MARKER_ENV] == codex.agent_id


async def test_agents_md_is_added_but_no_link_out_or_to_a_secret(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "AGENTS.md").write_text("Use tabs.", encoding="utf-8")
    assert _agents_md(repo) == "Use tabs."
    (repo / ".env").write_text("TOKEN=x", encoding="utf-8")
    (tmp_path / "outside").write_text("private", encoding="utf-8")
    for target in (repo / ".env", tmp_path / "outside"):
        (repo / "AGENTS.md").unlink()
        os.symlink(target, repo / "AGENTS.md")
        assert _agents_md(repo) == ""
