"""What OpenCode is started with: config, environment, shell script, MCP entries."""

import dataclasses
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from support.openai_server import StandIn

from claude_sessions.agents.acp import AcpAdapter
from claude_sessions.agents.acp.opencode import OpenCodeProfile, profile
from claude_sessions.agents.acp.opencode.config import config_for
from claude_sessions.agents.acp.opencode.launch_env import process_env, write_shell
from claude_sessions.agents.acp.opencode.profile import offered_tools
from claude_sessions.agents.acp.opencode.role_text import TOOLS_TEXT
from claude_sessions.agents.adapter import LaunchSpec, PrivateSpec, ToolCall
from claude_sessions.agents.local import LocalModel
from claude_sessions.agents.tool_gate import SECRET_REFUSED
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.models import ModelChoices, Source, choices

SMALL = LocalModel("small", 8192, True, None, None, True)
BIG = LocalModel("big", 32768, True, None, None, True)


def _config(tmp_path: Path) -> dict:
    return config_for(
        "big", (BIG, SMALL), "http://127.0.0.1:9", tmp_path / "a", tmp_path, ("sessions",)
    )


def test_deny_all_comes_first(tmp_path: Path) -> None:
    rules = _config(tmp_path)["permissions"]
    assert rules[0] == {"action": "*", "resource": "*", "effect": "deny"}
    assert {r["action"] for r in rules if r["effect"] == "allow"} == {"question"}
    assert "sessions_*" in {r["action"] for r in rules if r["effect"] == "ask"}


def test_grep_never_asked_for(tmp_path: Path) -> None:
    assert "grep" not in {r["action"] for r in _config(tmp_path)["permissions"]}


def test_small_context_settings(tmp_path: Path) -> None:
    config = _config(tmp_path)
    assert config["compaction"] == {
        "auto": True,
        "background": False,
        "buffer": 8192 + 2048,
        "keep": {"tokens": 32768 // 6},
    }
    assert config["agents"] == {"title": {"disabled": True}}
    assert list(config["providers"]["signal-local"]["models"]) == ["big"]


@pytest.mark.parametrize(
    ("asker", "sent"),
    [
        ({"name": "Müll\nX: 1\ud800"}, {"X-Signal-Agent": "M%C3%BCll%0AX%3A%201%3F"}),
        # OpenCode would put the variable's value here.
        ({"name": "{env:HOME}"}, {"X-Signal-Agent": "%7Benv%3AHOME%7D"}),
        ({"role": "main"}, {"X-Signal-Agent": "main"}),
        (
            {"name": "Tax", "private": PrivateSpec((), Path("/p"))},
            {"X-Signal-Agent": "private", "X-Signal-Private": "1"},
        ),
    ],
)
def test_requests_name_the_agent_but_not_a_private_one(tmp_path: Path, asker, sent) -> None:
    spec = LaunchSpec(tmp_path, "big", "default", **asker)
    config = config_for("big", (BIG,), "http://127.0.0.1:9", tmp_path, tmp_path, (), asker=spec)
    assert config["providers"]["signal-local"]["settings"]["headers"] == sent


def test_agents_md_link_out_of_the_repo_is_not_read(tmp_path: Path) -> None:
    repo, secret = tmp_path / "repo", tmp_path / "secret.txt"
    repo.mkdir()
    secret.write_text("x")
    try:
        (repo / "AGENTS.md").symlink_to(secret)
    except OSError:
        pytest.skip("no links here")
    config = config_for("big", (BIG,), "http://127.0.0.1:9", tmp_path / "a", repo, ())
    assert config["instructions"] == [str(tmp_path / "a" / "role.md")]


def test_env_is_an_allowlist(tmp_path: Path) -> None:
    daemon = {
        "PATH": "/bin",
        "HOME": "/h",
        "LC_ALL": "C",
        "ANTHROPIC_API_KEY": "k",
        "OPENCODE_CONFIG": "/evil",
        "HTTP_PROXY": "http://x",
        "XDG_CONFIG_HOME": "/c",
        "SIGNAL_AGENT_ROLE": "main",
    }
    env = process_env(tmp_path, "manager", "s-1", {}, daemon)
    assert not {"ANTHROPIC_API_KEY", "OPENCODE_CONFIG", "HTTP_PROXY", "XDG_CONFIG_HOME"} & set(env)
    assert env["SIGNAL_AGENT_ROLE"] == "manager" and env["SIGNAL_AGENT_ID"] == "s-1"
    assert env["XDG_DATA_HOME"] == str(tmp_path / "data")


@pytest.mark.skipif(sys.platform == "win32", reason="the shell is bash")
def test_shell_script_restores_folders(tmp_path: Path) -> None:
    script = write_shell(tmp_path, {"XDG_DATA_HOME": "/real data"})
    moved = {"XDG_DATA_HOME": "/moved", "XDG_CACHE_HOME": "/moved", "OPENCODE_DB": "x"}
    moved |= {"OPENCODE_PASSWORD": "p", "PATH": "/usr/bin:/bin"}
    out = subprocess.run(
        [str(script), "-c", "env"], env=moved, capture_output=True, text=True, check=True
    )
    seen = dict(line.split("=", 1) for line in out.stdout.splitlines() if "=" in line)
    assert seen["XDG_DATA_HOME"] == "/real data"
    assert "XDG_CACHE_HOME" not in seen and not [k for k in seen if k.startswith("OPENCODE_")]
    assert script.stat().st_mode & 0o777 == 0o700


@pytest.mark.asyncio
async def test_identity_reaches_mcp_servers(tmp_path: Path, monkeypatch) -> None:
    server = {"command": "uv", "args": ["run", "x"]}
    monkeypatch.setattr(profile, "servers_for", lambda spec: {"sessions": server})
    with StandIn(["big"], kind=_lm_studio(32768)) as stand_in:
        _use(monkeypatch, stand_in.url)
        spec = LaunchSpec(tmp_path, "big", "default", "s", role="manager", agent_id="s-9")
        spec = dataclasses.replace(spec, listed_commands=("/opt/tool look",))
        launched = await profile.OpenCodeProfile(tmp_path / "state", "opencode").prepare(spec)
    assert launched.env["SIGNAL_AGENT_ID"] == "s-9"  # MCP servers inherit OpenCode's.
    [role] = (tmp_path / "state").rglob("role.md")
    assert "`/opt/tool look`" in role.read_text()
    (entry,) = launched.mcp_servers
    assert entry["command"] == "/usr/bin/env" and entry["args"][-3:] == ["uv", "run", "x"]
    assert entry["args"][:2] == ["-u", "SIGNAL_ROOM_RUN"]
    assert json.loads(launched.env["OPENCODE_CONFIG_CONTENT"])["model"] == "signal-local/big"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "context", "words"),
    [("big", 8192, "tokens of context"), ("gone", 32768, "has no model")],
)
async def test_start_refused_in_words(
    tmp_path: Path, monkeypatch, model: str, context: int, words: str
) -> None:
    with StandIn(["big"], kind=_lm_studio(context)) as stand_in:
        _use(monkeypatch, stand_in.url)
        spec = LaunchSpec(tmp_path, model, "default", "s", role="manager", agent_id="s-9")
        with pytest.raises(SessionError, match=words):
            await profile.OpenCodeProfile(tmp_path, "opencode").prepare(spec)


@pytest.mark.asyncio
async def test_an_abliterated_model_is_checked_then_only_reads(
    tmp_path: Path, monkeypatch, model_settings
) -> None:
    async def decide(call: ToolCall) -> bool:
        return True

    servers = {"sessions": {"command": "uv", "args": []}}
    monkeypatch.setattr(profile, "servers_for", lambda spec: servers)
    spec = LaunchSpec(tmp_path, "big", "default", "s", role="manager", agent_id="a1")
    spec = dataclasses.replace(spec, is_abliterated=True, listed_commands=("/opt/tool look",))
    local = profile.OpenCodeProfile(tmp_path / "state", "opencode")
    with StandIn(["big"], kind=_lm_studio(32768)) as stand_in:
        content = {"version": 1, "sources": {"local": True}, "local": {"base_url": stand_in.url}}
        table = {"abliterated": {"marked": ["local/big"]}}
        model_settings.write_text(json.dumps(content | table))
        with pytest.raises(SessionError, match="isn't pinned"):
            await local.prepare(spec)
        assert not (tmp_path / "state").exists()  # Refused before anything is written.

        async def pinned(ref, choices) -> None:
            return None

        monkeypatch.setattr(profile.checks, "require", pinned)
        launched = await local.prepare(spec)

    config = json.loads(launched.env["OPENCODE_CONFIG_CONTENT"])
    asked = {rule["action"] for rule in config["permissions"] if rule["effect"] == "ask"}
    assert asked == {"read", "glob", "external_directory"} and launched.mcp_servers == ()
    answerer = local.answerer(spec, decide, None)
    edit = {"path": "a.py", "oldString": "a", "newString": "b"}
    assert not await answerer.allows({"toolCallId": "1", "name": "edit", "rawInput": edit})
    [role] = (tmp_path / "state").rglob("role.md")
    assert "/opt/tool" not in role.read_text()  # It can't run them.
    assert AcpAdapter(local).guards_abliterated is True


def _lm_studio(context: int):
    from support.local_kinds import LmStudio

    return LmStudio({"big": {"state": "loaded", "loaded_context_length": context}})


def _use(monkeypatch, url: str) -> None:
    picked = ModelChoices(
        sources={Source.CLAUDE: True, Source.CODEX: False, Source.LOCAL: True},
        local=choices.LocalSettings(base_url=url),
    )
    monkeypatch.setattr(profile, "load_choices", lambda: picked)


@pytest.mark.asyncio
@pytest.mark.usefixtures("example_mcp_checkout")
async def test_a_local_managers_card_free_tools(tmp_path: Path) -> None:
    asked: list[str] = []

    async def decide(call: ToolCall) -> bool:
        asked.append(call.tool_name)
        return True

    spec = LaunchSpec(
        cwd=tmp_path,
        model="m",
        permission_mode="default",
        session_id="s",
        role="manager",
        agent_id="a1",
    )
    answerer = OpenCodeProfile(tmp_path / "state", "opencode").answerer(spec, decide, None)
    names = ("sessions_report_progress", "sessions_wait_for", "sessions_cancel_wait")
    names = (*names, "sessions_start_helper")
    others = ("sessions_start_session", "sessions_move_off_local", "sessions_adopt_session")
    for number, name in enumerate((*names, *others)):
        call = {"toolCallId": str(number), "name": name, "rawInput": {"a": 1}}
        assert await answerer.allows(call)
    assert asked == [f"mcp__sessions__{n.removeprefix('sessions_')}" for n in others]


def test_only_a_local_managers_sessions_tools_are_cut() -> None:
    assert offered_tools("main") == {} and offered_tools("helper") == {}
    offered = ("report_progress", "wait_for", "cancel_wait", "start_helper", "move_off_local")
    assert offered_tools("manager") == {"sessions": offered}


@pytest.mark.asyncio
@pytest.mark.parametrize("role", ["helper", "helper_reviewer"])
async def test_a_local_helper_keeps_a_helpers_limits(tmp_path: Path, role: str) -> None:
    async def decide(call: ToolCall) -> bool:
        return True

    spec = LaunchSpec(tmp_path, "m", "default", "s", role=role, agent_id="a1")
    answerer = OpenCodeProfile(tmp_path / "state", "opencode").answerer(spec, decide, None)

    async def allows(number: int, name: str, given: dict) -> bool:
        return await answerer.allows({"toolCallId": str(number), "name": name, "rawInput": given})

    assert profile.servers_for(spec) == {}
    assert not await allows(1, "sessions_start_helper", {"a": 1})
    edit = {"path": "a.py", "oldString": "a", "newString": "b"}
    assert await allows(2, "edit", edit) is (role == "helper")


@pytest.mark.asyncio
@pytest.mark.parametrize(("context", "is_loaded"), [(32_768, True), (262_144, False)])
async def test_main_needs_more_context_loaded(
    tmp_path: Path, monkeypatch, context: int, is_loaded: bool
) -> None:
    model = LocalModel("big", context, True, None, None, is_loaded)

    async def listed(endpoint: str) -> tuple[LocalModel, ...]:
        return (model,)

    _use(monkeypatch, "http://127.0.0.1:9")
    monkeypatch.setattr(profile, "list_local", listed)
    main = LaunchSpec(tmp_path, "big", "default", "s", role="main", agent_id="s-9")
    opencode = profile.OpenCodeProfile(tmp_path, "opencode")
    with pytest.raises(SessionError, match="48,000"):
        await opencode.prepare(main)


def test_a_path_that_cant_be_expanded_gives_no_reason(tmp_path: Path, monkeypatch) -> None:
    def unknown(path: Path) -> Path:
        raise RuntimeError("Could not determine home directory.")

    monkeypatch.setattr(Path, "expanduser", unknown)
    spec = LaunchSpec(tmp_path, "m", "default", "s", role="manager", agent_id="a1")
    answerer = OpenCodeProfile(tmp_path / "state", "opencode").answerer(spec, None, None)
    call = {"toolCallId": "1", "name": "read", "rawInput": {"path": "~nosuchuser/x"}}
    assert answerer.why_refused(call) == ""


@pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("rg"), reason="local agents are Linux only"
)
@pytest.mark.asyncio
async def test_the_recommended_search_runs_unasked(tmp_path: Path) -> None:
    asked: list[str] = []

    async def decide(call: ToolCall) -> bool:
        asked.append(call.tool_input["command"])
        return True

    spec = LaunchSpec(
        cwd=tmp_path,
        model="m",
        permission_mode="default",
        session_id="s",
        role="manager",
        agent_id="a1",
    )
    answerer = OpenCodeProfile(tmp_path / "state", "opencode").answerer(spec, decide, None)

    async def run(number: int, command: str) -> tuple[bool, str]:
        call = {"toolCallId": str(number), "name": "shell", "rawInput": {"command": command}}
        return await answerer.allows(call), answerer.why_refused(call)

    assert "plain `rg`" in TOOLS_TEXT and "leaving out" not in TOOLS_TEXT
    assert await run(1, "rg 'words'") == (True, "")
    assert await run(2, "rg -g '!.env' words") == (False, f"{SECRET_REFUSED} Matched: .env")
    assert asked == []
    assert await run(3, "rg 'words' | sort") == (True, "")
    assert asked == ["rg 'words' | sort"]
