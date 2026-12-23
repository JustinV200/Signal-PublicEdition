"""The console's health rows, from fake state and settings files in a temp folder.

Never the real .state or settings: every path comes from tmp_health_paths.
"""

import json
import sys
from datetime import datetime

import pytest
from conftest import tmp_health_paths

from signal_console.health import ATTENTION, OK, HealthRow, health_rows, server_check
from signal_console.health.port_holder import PortHolder, project_from_paths
from signal_console.venv_marker import write_marker

NOW = datetime(2026, 11, 17, 12, 0).astimezone()


def _row(rows: list[HealthRow], row_id: str) -> HealthRow:
    return next(row for row in rows if row.id == row_id)


def test_venv_row_shows_only_for_a_stale_marker(tmp_path) -> None:
    paths = tmp_health_paths(tmp_path)
    project = paths.tool_root
    (project / ".venv").mkdir(parents=True)
    (project / "uv.lock").write_text("lock", encoding="utf-8")
    assert "venv" not in [row.id for row in health_rows(paths, NOW)]  # marker missing
    write_marker(project)
    assert "venv" not in [row.id for row in health_rows(paths, NOW)]  # matches
    (project / "uv.lock").write_text("newer lock", encoding="utf-8")
    row = _row(health_rows(paths, NOW), "venv")  # differs
    assert row.level == ATTENTION
    assert "setup sync console" in row.fix


WINDOWS_ONLY = pytest.mark.skipif(sys.platform != "win32", reason="Windows-only fixture")


@pytest.mark.parametrize(
    ("program", "process_paths", "named"),
    [
        # uv's venv launcher: the base python listens, the checkout shows in its command line
        pytest.param(
            "python.exe",
            [r"C:\Python312\python.exe", r"D:\Other\Signal\tools\console\.venv\Scripts\python.exe"],
            r"the console of another checkout, D:\Other\Signal",
            marks=WINDOWS_ONLY,
        ),
        # nothing readable without elevation: only "another program"
        ("", [], "Another program holds port 1"),
    ],
)
def test_port_held_by_another_checkout_names_it_and_the_fix(
    tmp_path, monkeypatch, program, process_paths, named
):
    holder = PortHolder(4242, program, project_from_paths(process_paths))
    monkeypatch.setattr(server_check, "find_port_holder", lambda port: holder)

    row = _row(health_rows(tmp_health_paths(tmp_path), NOW), "port")

    assert row.level == ATTENTION
    assert named in row.words
    assert row.fix is not None and "--port <a free port>" in row.fix
    assert row.command is None


async def test_health_route_returns_rows_without_secrets(console):
    (console.state_dir / "local-key").write_text(console.services.local_key)

    signed_out = await console.client.get("/api/health")
    response = await console.client.get("/api/health", headers=console.page_headers())

    assert signed_out.status == 401
    body = await response.text()
    rows = json.loads(body)["rows"]
    ids = {row["id"] for row in rows}
    assert {"server", "port", "web-build", "hub-log"} <= ids
    # Claims and the turn hook are gone (x01): doctor and /api/health have no row for them.
    assert not ids & {"claim", "turn-hook", "hook-report"}
    assert all(row["fix"] for row in rows if row["level"] != OK)
    secrets = [console.services.local_key, console.token]
    assert not [secret for secret in secrets if secret in body or json.dumps(secret)[1:-1] in body]
