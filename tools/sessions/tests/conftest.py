"""Fixtures shared by every test folder."""

import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from support.approval_daemon import WAIT_S, ApprovalDaemon

from claude_sessions.agents import mcp_servers
from claude_sessions.agents.claude import sign_in
from claude_sessions.models.picks import pick_inputs


@pytest_asyncio.fixture
async def make_daemon(tmp_path: Path):
    """Builds and starts one ApprovalDaemon (approval and question routing); closes it after."""
    started: list[ApprovalDaemon] = []

    async def make(timeout_s: float = WAIT_S) -> ApprovalDaemon:
        daemon = ApprovalDaemon(tmp_path, timeout_s)
        await daemon.start()
        started.append(daemon)
        return daemon

    yield make
    for daemon in started:
        await daemon.close()


GO_VERDICT = b'{"verdict": "go", "code": "ok", "reason": ""}'


@pytest.fixture(autouse=True)
def _no_real_usage_tool(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fake the usage CLI, so no test runs the real tool, reads real usage or writes its ledger."""

    async def fake_usage_command(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        return GO_VERDICT if args[0] == "check" else b""

    for module in ("usage_guard.check", "usage_report.reporter"):
        monkeypatch.setattr(
            f"claude_sessions.daemon.{module}.run_usage_command", fake_usage_command
        )


@pytest.fixture(autouse=True)
def _no_real_claude_sign_in(monkeypatch: pytest.MonkeyPatch) -> None:
    """list_models asks `claude auth status`: never the real CLI, nor another test's answer."""

    def no_cli() -> list[str]:
        raise OSError("no claude in tests")

    monkeypatch.setattr(sign_in, "_command", no_cli)
    monkeypatch.setattr(sign_in, "_seen", None)


@pytest.fixture(autouse=True)
def model_files(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch):
    """Point models.toml and the ceiling file at empty tmp paths (no limit, default models).

    Returns (models_file, ceiling_file); a test writes them to set a model or a ceiling.
    """
    folder = tmp_path_factory.mktemp("models")
    models_file, ceiling_file = folder / "models.toml", folder / "model-ceiling.json"
    monkeypatch.setattr("claude_sessions.models.role_models.MODELS_FILE", models_file)
    monkeypatch.setattr("claude_sessions.models.ceiling_path.CEILING_FILE", ceiling_file)
    return models_file, ceiling_file


@pytest.fixture(autouse=True)
def model_settings(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch):
    """Point the model settings at a missing tmp file: never the owner's real ones.

    Returns its path; a test writes it to switch a source on.
    """
    path = tmp_path_factory.mktemp("model-settings") / "model-settings.json"
    monkeypatch.setattr("claude_sessions.models.choices.CHOICES_FILE", path)
    return path


@pytest.fixture(autouse=True)
def setups_file(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch):
    """Point the owner's named managers at a missing tmp file, never the real one.

    Returns its path; a test writes it to set some up (support.named).
    """
    path = tmp_path_factory.mktemp("named") / "named-managers.json"
    monkeypatch.setattr("claude_sessions.named.setups.SETUPS_FILE", path)
    return path


@pytest.fixture(autouse=True)
def _no_real_claude_settings(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Room launches read the owner's Claude settings: never this PC's real ones."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path_factory.mktemp("claude")))


@pytest.fixture(autouse=True)
def _no_remembered_pick_inputs() -> None:
    """Each test reads usage and the local models afresh."""
    pick_inputs.forget()


@pytest.fixture
def short_tmp() -> Iterator[Path]:
    """A temporary folder with a short path.

    Claude Code names a transcript folder after the full working-directory
    path, so a fake transcript for a folder under pytest's long tmp_path
    passes Windows' 260-character path limit.
    """
    folder = Path(tempfile.mkdtemp(prefix="cs")).resolve()
    yield folder
    shutil.rmtree(folder, ignore_errors=True)


@pytest.fixture(autouse=True)
def _own_state_dir(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Room runs write and delete under the state folder: never the real one."""
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(tmp_path_factory.mktemp("state")))


@pytest.fixture
def example_mcp_checkout(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """This checkout's MCP servers come from a temp folder holding .mcp.example.json as its
    .mcp.json: the real one is the owner's own file, which a fresh clone doesn't have."""
    checkout = tmp_path_factory.mktemp("checkout")
    shutil.copyfile(mcp_servers.REPO_ROOT / ".mcp.example.json", checkout / ".mcp.json")
    find_main = mcp_servers.main_checkout_for
    # Only this checkout is redirected: a run's own folder is still looked up as it is.
    monkeypatch.setattr(
        mcp_servers,
        "main_checkout_for",
        lambda cwd: checkout if cwd == mcp_servers.REPO_ROOT else find_main(cwd),
    )
