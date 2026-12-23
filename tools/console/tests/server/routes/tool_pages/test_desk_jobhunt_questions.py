"""The job hunt question routes: bodies are checked first, answers stay out of activity rows."""

import json

import pytest
from fakes.desk_cli_kit import FakeCli

from signal_console.server.routes.tool_pages import common as tool_pages_common
from signal_console.server.tool_pages.desk.jobhunt import settings_cli

BASE = "/api/tools/jobhunt/questions"
QID = "q-0123456789"
URL = "https://jobs.example.test/apply/1"
VIEW = json.dumps({"questions": [], "retry": [], "result": {"id": QID}, "warnings": []})
CONFLICT = json.dumps({"conflict": {"id": QID, "old": "- old", "new": "- new"}})


@pytest.fixture
def jobhunt_repo(tmp_path, monkeypatch):
    """The routes' repo root: a throwaway folder with the jobhunt tool's pyproject."""
    (tmp_path / "tools" / "jobhunt").mkdir(parents=True)
    (tmp_path / "tools" / "jobhunt" / "pyproject.toml").write_text("", encoding="utf-8")
    monkeypatch.setattr(tool_pages_common, "REPO_ROOT", tmp_path)
    return tmp_path


async def test_get_without_the_cli_makes_no_call(pages, monkeypatch, tmp_path):
    monkeypatch.setattr(tool_pages_common, "REPO_ROOT", tmp_path)
    cli = FakeCli(monkeypatch, settings_cli)

    body = await (await pages.get(BASE)).json()

    assert body["available"] is False and cli.calls == []


@pytest.mark.parametrize(
    ("path", "body", "code", "stdout", "status", "rows"),
    [
        ("/answer", {"id": QID, "value": "maybe secret"}, 0, VIEW, 200, [f"answered {QID}"]),
        ("/answer", {"id": QID, "value": "x"}, 3, CONFLICT, 409, []),
        ("/answer", {"id": QID, "value": "x"}, 1, "", 400, []),
        ("/answer", {"id": QID, "value": "x"}, 2, "", 502, []),
        ("/answer", {"id": "q-1", "value": "x"}, 0, VIEW, 400, []),
        ("/skip", {"url": URL}, 0, VIEW, 200, ["skipped an application"]),
        ("/skip", {"url": "javascript:alert(1)"}, 0, VIEW, 400, []),
    ],
)
async def test_jobhunt_questions_routes(
    pages, monkeypatch, jobhunt_repo, path, body, code, stdout, status, rows
):
    cli = FakeCli(monkeypatch, settings_cli)
    cli.answer((f"--value={body.get('value')}",), stdout, code, "jobhunt: refused")
    cli.answer((f"--url={body.get('url')}",), stdout, code, "jobhunt: refused")

    response = await pages.post(BASE + path, body)

    assert response.status == status
    reply = await response.json()
    assert [r["text"] for r in pages.activity("jobhunt")] == rows
    # A bad id or url is refused before any command runs.
    assert len(cli.calls) == (0 if status == 400 and "refused" not in reply["error"] else 1)
    if status == 409:
        assert reply["conflict"] == {"id": QID, "old": "- old", "new": "- new"}
    assert "secret" not in json.dumps(pages.activity("jobhunt"))
