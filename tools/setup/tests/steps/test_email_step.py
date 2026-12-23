"""The email step: the address goes to the mail tool's own command, never into a tracked file."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from signal_setup import progress, registry
from signal_setup.cli import agent, main
from signal_setup.steps import run

ADDRESS = "me@example.com"
STEP = registry.by_id("mail").step("email")


@pytest.mark.parametrize(
    ("value", "exit_code", "status", "is_run"),
    [
        (ADDRESS, 0, progress.DONE, True),
        (ADDRESS, 2, progress.FAILED, True),  # the mail tool refused it
        ("no-at-sign", 0, progress.FAILED, False),
    ],
)
def test_the_address_is_saved_by_the_mail_tool_only(
    tmp_path: Path, monkeypatch, value, exit_code, status, is_run
) -> None:
    started = []
    monkeypatch.setattr(run.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setattr(
        run.subprocess,
        "run",
        lambda argv, **_: started.append(argv) or SimpleNamespace(returncode=exit_code),
    )

    agent.apply(tmp_path, "mail", "email", None, value)

    data = progress.load(tmp_path)
    assert [argv[-2:] for argv in started] == ([["owner-address", value]] if is_run else [])
    assert progress.step_status(data, "mail", "email") == status
    assert data["answers"].get("email") == (ADDRESS if status == progress.DONE else None)
    assert [p.name for p in tmp_path.iterdir()] == [".setup"]  # setup itself wrote nothing else


def test_status_says_the_address_is_missing(tmp_path: Path, monkeypatch, capsys) -> None:
    data = progress.load(tmp_path)
    progress.set_step(data, "mail", "email", progress.DONE)
    (tmp_path / ".setup").mkdir()
    (tmp_path / progress.PROGRESS_FILE).write_text(json.dumps(data), "utf-8")
    monkeypatch.setattr(main, "REPO_ROOT", tmp_path)

    def mail_line() -> str:
        assert main.main(["status"]) == 0
        return next(ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("mail "))

    assert "your email address is missing" in mail_line()
    (tmp_path / STEP.dst).parent.mkdir(parents=True)
    (tmp_path / STEP.dst).write_text(ADDRESS, "utf-8")
    assert "missing" not in mail_line()
