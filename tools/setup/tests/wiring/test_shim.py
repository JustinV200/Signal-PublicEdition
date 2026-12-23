"""The MCP shim: wiring syncs it when the plan's servers need it, and a tool whose server
would start through a missing shim fails its check. uv is faked (conftest's shim_syncs)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from signal_setup import platforms, progress, registry, sync, verify, wiring
from signal_setup.sync import marker, shim

REPO = Path(__file__).resolve().parents[4]


@pytest.fixture(autouse=True)
def _temp_checkout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The files wiring reads, a shim project with a lock, and a temp user settings file."""
    for name in (".mcp.example.json", ".env.example"):
        shutil.copyfile(REPO / name, tmp_path / name)
    (tmp_path / ".claude").mkdir()
    (tmp_path / shim.SHIM_PROJECT).mkdir(parents=True)
    (tmp_path / shim.SHIM_PROJECT / "uv.lock").write_text("lock")
    monkeypatch.setattr(wiring, "USER_SETTINGS", tmp_path / "home" / ".claude" / "settings.json")


def _install_shim(root: Path) -> None:
    """Give the shim's venv its program, as a sync would."""
    windows = platforms.current() == platforms.WINDOWS
    program = "Scripts/mcpshim.exe" if windows else "bin/mcpshim"
    path = root / shim.SHIM_PROJECT / ".venv" / program
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("x")


def _apply(root: Path, tool_id: str) -> list[str]:
    """Wire one finished tool; the notes."""
    data = progress.load(root)
    for step in registry.by_id(tool_id).steps:
        progress.set_step(data, tool_id, step.id, progress.DONE)
    plan = wiring.build_plan(registry.load(), data, "windows")
    return wiring.apply_plan(root, plan, "windows")


@pytest.mark.parametrize(
    ("tool_id", "installed", "behind", "synced"),
    [
        ("brief", False, False, 1),  # never synced
        ("brief", True, True, 1),  # behind uv.lock
        ("brief", True, False, 0),  # up to date
        ("usage", False, False, 0),  # no server in the plan
    ],
)
def test_wiring_syncs_the_shim_only_when_a_server_needs_it(
    tmp_path: Path, shim_syncs, capsys, tool_id, installed, behind, synced
) -> None:
    if installed:
        _install_shim(tmp_path)
        marker.write_marker(tmp_path / shim.SHIM_PROJECT)
    if behind:
        (tmp_path / shim.SHIM_PROJECT / "uv.lock").write_text("newer")

    assert _apply(tmp_path, tool_id) == []

    assert len(shim_syncs.calls) == synced
    assert all(argv[:2] == ["uv", "sync"] for argv in shim_syncs.calls)
    # stdout is `setup wire`'s JSON, so the progress line goes to stderr.
    out = capsys.readouterr()
    assert out.out == "" and ("MCP launcher" in out.err) == bool(synced)


def test_a_program_uv_does_not_miss_is_reinstalled(tmp_path: Path, shim_syncs) -> None:
    shim_syncs.installs = "--reinstall-package"  # a plain sync exits 0 and restores nothing

    assert _apply(tmp_path, "brief") == []

    assert len(shim_syncs.calls) == 2 and shim.has_program(tmp_path)


def test_a_sync_that_leaves_no_program_gives_the_note(tmp_path: Path, shim_syncs) -> None:
    shim_syncs.installs = "never"

    assert [sync.SYNC_COMMAND in note for note in _apply(tmp_path, "brief")] == [True]


def test_a_failed_sync_still_writes_the_config_and_says_what_to_run(
    tmp_path: Path, shim_syncs
) -> None:
    shim_syncs.code = 1

    notes = _apply(tmp_path, "brief")

    assert [sync.SYNC_COMMAND in note for note in notes] == [True]
    assert "brief" in json.loads((tmp_path / ".mcp.json").read_text("utf-8"))["mcpServers"]


def test_a_server_tool_fails_its_check_without_the_shim(tmp_path: Path, monkeypatch) -> None:
    # The tool's own check passes, as it did while every one of its servers was dead.
    monkeypatch.setattr(verify.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        verify.subprocess, "run", lambda argv, **_: subprocess.CompletedProcess(argv, 0, "", "")
    )
    brief, data = registry.by_id("brief"), progress.load(tmp_path)
    # Not in Claude Code's config yet: the launcher isn't due, so nothing is wrong.
    assert verify.check(tmp_path, brief, data).passed

    # A server made by hand that doesn't use the launcher works without it.
    (tmp_path / ".mcp.json").write_text('{"mcpServers": {"brief": {"command": "uv", "args": []}}}')
    assert verify.check(tmp_path, brief, data).passed

    shutil.copyfile(tmp_path / ".mcp.example.json", tmp_path / ".mcp.json")
    broken = verify.check(tmp_path, brief, data)
    assert (broken.passed, broken.command) == (False, sync.SYNC_COMMAND)
    assert verify.check(tmp_path, registry.by_id("usage"), data).passed  # no MCP server

    _install_shim(tmp_path)
    assert verify.check(tmp_path, brief, data).passed
