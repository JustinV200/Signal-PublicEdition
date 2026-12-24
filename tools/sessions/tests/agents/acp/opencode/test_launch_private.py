"""What OpenCode is started with for a private job: its own folder, its limits, no Signal
tools but ticked mail, and nothing it writes left in the shared folders."""

import dataclasses
from pathlib import Path

from claude_sessions.agents.acp.opencode import OpenCodeProfile, profile
from claude_sessions.agents.acp.opencode.launch_env import PRIVATE_FOLDERS, mcp_env, process_env
from claude_sessions.agents.adapter import LaunchSpec, PrivateSpec
from claude_sessions.roles import private_limits


def _spec(tmp_path: Path, *allow: str) -> LaunchSpec:
    spec = LaunchSpec(tmp_path, "m", "default", "s", role="manager", agent_id="s-1")
    return dataclasses.replace(spec, private=PrivateSpec(allow, tmp_path / "private" / "s-1"))


def test_everything_it_writes_is_in_its_own_folder(tmp_path: Path) -> None:
    spec = _spec(tmp_path)
    folder = OpenCodeProfile(tmp_path / "state", "opencode")._write_folder(spec, "")

    assert folder == spec.private.folder.resolve()
    assert all((folder / name).is_dir() for name in PRIVATE_FOLDERS)
    assert not (tmp_path / "state").exists()
    env = process_env(folder, "manager", "s-1", {}, {"HOME": "/h"}, is_private=True)
    moved = ("XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "TMPDIR")
    assert all(Path(env[name]).is_relative_to(folder) for name in moved)
    assert mcp_env({"HOME": "/h"}, is_private=True)["XDG_CONFIG_HOME"] == str(Path("/h/.config"))


def test_it_has_its_ticked_tools_and_no_signal_ones(tmp_path: Path) -> None:
    assert profile.servers_for(_spec(tmp_path, "shell", "web")) == {}
    assert set(profile.servers_for(_spec(tmp_path, "mail"))) <= {"mail"}
    assert profile._limits(_spec(tmp_path, "shell")) == private_limits(("shell",))
