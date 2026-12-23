"""Tests for build_options: what a managed Claude session launches with."""

import json
import os
import sys
from pathlib import Path

import pytest

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options, pdeathsig_exec
from claude_sessions.approvals import PermissionModeError

SESSION_ID = "11111111-1111-4111-8111-111111111111"


async def _allow(*_: object) -> None:
    """A can_use_tool stand-in; build_options only stores it."""


def test_options_behave_like_the_owners_normal_sessions(tmp_path: Path) -> None:
    spec = LaunchSpec(tmp_path, "sonnet", "acceptEdits", session_id=SESSION_ID)

    options = build_options(spec, _allow)

    assert options.setting_sources == ["user", "project", "local"]
    assert options.system_prompt == {"type": "preset", "preset": "claude_code"}
    assert options.permission_mode == "acceptEdits"
    assert options.can_use_tool is _allow
    assert (options.cwd, options.model, options.session_id) == (str(tmp_path), "sonnet", SESSION_ID)
    flag_permissions = json.loads(options.settings)["permissions"]
    assert flag_permissions["disableBypassPermissionsMode"] == "disable"
    # Shell readers are denied by name too (aliases such as gc and type included).
    assert "PowerShell(Get-Content *.env*)" in flag_permissions["deny"]
    assert options.env["SIGNAL_BRIEF_SURFACE"] == "managed"
    # Token deltas and subagents' own text both reach the translator.
    assert options.include_partial_messages and options.forward_subagent_text


@pytest.mark.parametrize(
    "secret_path",
    [
        "//**/.env",
        "//**/.env.*",
        "//**/*.env",
        # Mail sign-ins, google_client.json, and the whiteboard, console and sessions tokens.
        "//**/.state/**",
        # The hub's IPC and Spotify tokens.
        "//**/.cache/**",
        "//**/tools/browser/.profile/**",
        "//**/tools/browser/.screenshots/**",
        # The vault store.
        "~/AppData/Local/signal-vault/**",
        # Linux: the vault store, and a real browser profile.
        "~/.local/share/signal-vault/**",
        "~/.config/google-chrome/**",
        "~/.ssh/**",
        "~/.claude/.credentials.json",
        "~/.claude/ide/**",
    ],
)
def test_options_deny_reads_and_writes_of_each_secret_path(
    tmp_path: Path, secret_path: str
) -> None:
    options = build_options(LaunchSpec(tmp_path, None, "default", session_id=SESSION_ID), _allow)

    deny_rules = json.loads(options.settings)["permissions"]["deny"]

    assert {f"Read({secret_path})", f"Edit({secret_path})"} <= set(deny_rules)


def test_options_refuse_bypass_and_need_exactly_one_session_source(tmp_path: Path) -> None:
    with pytest.raises(PermissionModeError):
        build_options(
            LaunchSpec(tmp_path, None, "bypassPermissions", session_id=SESSION_ID), _allow
        )
    with pytest.raises(ValueError, match="exactly one"):
        build_options(LaunchSpec(tmp_path, None, "default"), _allow)
    resumed = build_options(LaunchSpec(tmp_path, None, "plan", resume=SESSION_ID), _allow)
    assert (resumed.resume, resumed.session_id, resumed.model) == (SESSION_ID, None, None)


def test_options_run_claude_through_the_parent_death_wrapper_on_posix(tmp_path: Path) -> None:
    options = build_options(LaunchSpec(tmp_path, None, "default", session_id=SESSION_ID), _allow)

    if not sys.platform.startswith("linux"):  # Windows has a job object; macOS has no prctl
        assert options.cli_path is None
        return
    launcher = Path(str(options.cli_path))
    assert "pdeathsig_exec.py" in launcher.read_text(encoding="utf-8")
    assert options.env["SIGNAL_SESSIONS_DAEMON_PID"] == str(os.getpid())


def test_options_use_strict_mcp_config_only_in_a_worktree(tmp_path: Path) -> None:
    main = tmp_path / "main"
    (main / ".git" / "worktrees" / "wt").mkdir(parents=True)
    servers = {"x": {"command": "node", "args": []}}
    (main / ".mcp.json").write_text(json.dumps({"mcpServers": servers}), encoding="utf-8")
    wt = tmp_path / "wt"
    wt.mkdir()
    gitdir = main / ".git" / "worktrees" / "wt"
    (wt / ".git").write_text(f"gitdir: {gitdir}", encoding="utf-8")
    plain = tmp_path / "plain"
    plain.mkdir()

    in_wt = build_options(LaunchSpec(wt, None, "default", session_id=SESSION_ID), _allow)
    elsewhere = build_options(LaunchSpec(plain, None, "default", session_id=SESSION_ID), _allow)

    assert in_wt.strict_mcp_config is True and set(in_wt.mcp_servers) == {"x"}
    assert elsewhere.strict_mcp_config is False and elsewhere.mcp_servers == {}


def test_exec_helper_runs_claude_unguarded_without_the_daemon_pid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The SDK's `claude -v` version check runs the wrapper with no daemon env.
    monkeypatch.delenv(pdeathsig_exec.DAEMON_PID_ENV, raising=False)
    execs: list[tuple[str, list[str]]] = []

    def fake_execv(path: str, argv: list[str]) -> None:
        execs.append((path, argv))
        raise SystemExit(0)  # stand-in for exec never returning

    monkeypatch.setattr(os, "execv", fake_execv)

    with pytest.raises(SystemExit):
        pdeathsig_exec.main(["claude", "-v"])

    assert execs == [("claude", ["claude", "-v"])]
