"""The desk pages' action routes: bodies are checked before any command runs."""

import json
from types import SimpleNamespace

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.paths import REPO_ROOT
from signal_console.server.routes.tool_pages import common as tool_pages_common
from signal_console.server.tool_pages.desk.jobhunt import actions as jobhunt_actions
from signal_console.server.tool_pages.desk.jobhunt import commands as jobhunt_commands
from signal_console.server.tool_pages.desk.jobhunt import settings_cli as jobhunt_settings_cli
from signal_console.server.tool_pages.desk.jobhunt.attachments import MAX_ATTACH_BYTES
from signal_console.server.tool_pages.desk.keyforge import actions as keyforge_actions
from signal_console.server.tool_pages.desk.trading_desk import actions as trading_actions
from signal_console.server.tool_pages.frame import CliResult

PAUSE = "/api/tools/trading-desk/pause"
OPEN = "/api/tools/keyforge/open"
RUN = "/api/tools/jobhunt/run"
STOP = "/api/tools/jobhunt/stop"


@pytest.fixture(autouse=True)
def windows_jobhunt(monkeypatch):
    """The job hunt routes are checked with Windows' commands."""
    monkeypatch.setattr(jobhunt_commands, "sys", SimpleNamespace(platform="win32"))


@pytest.mark.parametrize(
    ("body", "exit_code", "status", "argv_end", "row"),
    [
        ({"paused": "yes"}, 0, 400, None, None),
        ({"book": "-x", "paused": True}, 0, 400, None, None),
        ({"book": "swing", "paused": True}, 1, 502, ("pause", "swing"), None),
        (
            {"book": "swing", "paused": True},
            0,
            200,
            ("pause", "swing"),
            "swing paused from this page",
        ),
        (
            {"book": None, "paused": False},
            0,
            200,
            ("resume", "--all"),
            "every book resumed from this page",
        ),
    ],
)
async def test_pause_route(pages, monkeypatch, body, exit_code, status, argv_end, row):
    cli = FakeCli(monkeypatch, trading_actions)
    if argv_end:
        cli.answer(argv_end, code=exit_code, stderr="trading-desk pause: the daemon isn't running")

    response = await pages.post(PAUSE, body)

    assert response.status == status
    assert (cli.count(argv_end) == 1) if argv_end else not cli.calls
    activity = [r["text"] for r in pages.activity("trading-desk")]
    assert activity == ([row] if row else [])
    if status == 502:
        assert (await response.json())["error"] == "the daemon isn't running"


async def test_keyforge_open_refuses_while_the_model_is_missing(pages, monkeypatch):
    cli = FakeCli(monkeypatch, keyforge_actions)
    summary = {"words": "best_model.pt not found", "model_dir": "C:\\m"}
    cli.answer(("keyforge", "check"), json.dumps(summary), code=1)
    spawned = []
    monkeypatch.setattr(keyforge_actions, "spawn_detached", lambda *a: spawned.append(a))

    response = await pages.post(OPEN, {})

    assert response.status == 409
    assert (await response.json())["error"] == "put the model files in place first"
    assert spawned == [] and pages.activity("keyforge") == []


@pytest.mark.parametrize(
    ("task", "has_log", "status", "error"),
    [
        (None, False, 409, "no scheduled task"),
        ({"state": "off", "running": False}, False, 409, "the task is off"),
        ({"state": "on", "running": True}, False, 409, "a run is going"),
        ({"state": "on", "running": False}, True, 200, None),
        ({"state": "on", "running": False}, False, 504, "no run log appeared"),
    ],
)
async def test_jobhunt_run_route(pages, monkeypatch, tmp_path, task, has_log, status, error):
    rows = [{"tool": "jobhunt", "name": "Signal job applications", **task}] if task else []
    pages.canned("autostart", rows)
    monkeypatch.setattr(jobhunt_actions, "logs_folder", lambda _root: tmp_path)
    monkeypatch.setattr(jobhunt_actions, "RUN_START_WAIT_S", 0.1)
    monkeypatch.setattr(jobhunt_actions, "RUN_START_POLL_S", 0.02)
    started = []

    async def start_task(argv, cwd=None, timeout_s=None):
        started.append(argv)
        if has_log:
            (tmp_path / "2026-12-15-140001.log").write_text("x", encoding="utf-8")
        return CliResult(0, "", "")

    monkeypatch.setattr(jobhunt_actions, "run_tool_cli", start_task)

    response = await pages.post(RUN, {})

    body = await response.json()
    assert response.status == status
    if error:
        assert error in body["error"]
    else:
        assert body == {"ok": True, "log": "2026-12-15-140001.log"}
    assert len(started) == (1 if status in (200, 504) else 0)
    assert [r["text"] for r in pages.activity("jobhunt")] == (
        ["run started from this page"] if status == 200 else []
    )


@pytest.mark.parametrize(
    ("code", "summary", "status"),
    [(0, {"words": "run stopped"}, 200), (1, {"words": "no run is going"}, 409)],
)
async def test_jobhunt_stop_route(pages, monkeypatch, code, summary, status):
    cli = FakeCli(monkeypatch, jobhunt_actions)
    cli.answer((str(REPO_ROOT / "tools" / "jobhunt" / "stop.ps1"),), json.dumps(summary), code=code)
    response = await pages.post(STOP, {})

    assert response.status == status
    activity = [r["text"] for r in pages.activity("jobhunt")]
    assert activity == (["run stopped from this page"] if status == 200 else [])


SETTINGS = "/api/tools/jobhunt/run-settings"
NOTES = "/api/tools/jobhunt/notes"
ATTACH = "/api/tools/jobhunt/attachment?name=cv.pdf"
SHOWN = json.dumps({"settings": {}, "notes": []})


@pytest.fixture
def jobhunt_repo(tmp_path, monkeypatch):
    """The routes' repo root: a throwaway folder with the jobhunt tool's pyproject."""
    (tmp_path / "tools" / "jobhunt").mkdir(parents=True)
    (tmp_path / "tools" / "jobhunt" / "pyproject.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr(tool_pages_common, "REPO_ROOT", tmp_path)
    return tmp_path


async def test_run_settings_get_without_the_cli_makes_no_call(pages, monkeypatch, tmp_path):
    monkeypatch.setattr(tool_pages_common, "REPO_ROOT", tmp_path)
    cli = FakeCli(monkeypatch, jobhunt_settings_cli)

    body = await (await pages.get(SETTINGS)).json()

    assert body["available"] is False and cli.calls == []


@pytest.mark.parametrize(
    ("per_run", "code", "stdout", "stderr", "status", "rows"),
    [
        (7, 0, SHOWN, "", 200, ["run settings saved"]),
        (70, 1, "", "jobhunt: [run] per_run must be 1 to 10", 400, []),
        (8, 0, "not json", "", 502, []),
        ("9", 0, SHOWN, "", 400, []),
    ],
)
async def test_run_settings_post(
    pages, monkeypatch, jobhunt_repo, per_run, code, stdout, stderr, status, rows
):
    cli = FakeCli(monkeypatch, jobhunt_settings_cli)
    cli.answer((f"--per-run={per_run}",), stdout, code, stderr)

    response = await pages.post(SETTINGS, {"run": {"per_run": per_run}})

    assert response.status == status
    assert [r["text"] for r in pages.activity("jobhunt")] == rows
    # A wrong type is refused before any command runs; the CLI's words come back as typed.
    assert len(cli.calls) == (0 if per_run == "9" else 1)
    if stderr:
        assert (await response.json())["error"] == "[run] per_run must be 1 to 10"


async def test_note_routes_check_before_any_call_and_attachments_stream(
    pages, monkeypatch, jobhunt_repo
):
    cli = FakeCli(monkeypatch, jobhunt_settings_cli)

    assert (await pages.post(NOTES + "/remove", {"id": "x; rm"})).status == 400
    assert (await pages.post(NOTES, {"text": "  "})).status == 400
    assert (await pages.post(NOTES, {"text": "hi", "file": "../x.pdf"})).status == 400
    assert cli.calls == []
    # 100 KB is past the app's 64 KB body limit: it only saves because the body is streamed.
    pdf = b"%PDF-" + b"0" * 100_000
    headers = pages.console.page_headers()
    response = await pages.console.client.post(ATTACH, data=pdf, headers=headers)

    saved = (await response.json())["file"]
    assert response.status == 200 and saved.endswith("-cv.pdf")
    folder = jobhunt_repo / "life" / "areas" / "job-search" / "attachments"
    assert (folder / saved).read_bytes() == pdf
    over = b"%PDF-" + b"0" * MAX_ATTACH_BYTES
    assert (await pages.console.client.post(ATTACH, data=over, headers=headers)).status == 413
