"""Fixtures for the questions tests: tmp files, and no real scheduled task."""

import csv

import pytest
from signal_brief import BriefPaths

from jobhunt_tool import paths
from jobhunt_tool.cli import questions_commands
from jobhunt_tool.questions import QuestionFiles

CSV_HEADER = ["date", "company", "title", "location", "url", "ats", "status", "notes"]


@pytest.fixture
def files(tmp_paths, monkeypatch) -> QuestionFiles:
    """QuestionFiles under tmp_path, with a small profile.md; the real task is never read."""
    monkeypatch.setattr(questions_commands, "read_task_state", lambda: "on")
    slots = {"09:00": ("mon", "tue", "wed", "thu", "fri", "sat", "sun")}
    monkeypatch.setattr(questions_commands, "read_task_slots", lambda: slots)
    paths.PROFILE_PATH.write_text("# Profile\n\nName: Robin\n", encoding="utf-8", newline="")
    return QuestionFiles(
        paths.QUESTIONS_PATH,
        paths.APPLICATIONS_PATH,
        paths.PROFILE_PATH,
        paths.QUESTIONS_LOCK,
        BriefPaths(state_dir=paths.BRIEF_STATE_DIR),
    )


@pytest.fixture
def write_rows(files):
    """A function writing applications.csv from (url, status) pairs."""

    def write(*rows: tuple[str, str]) -> None:
        with files.applications.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(CSV_HEADER)
            for url, status in rows:
                writer.writerow(
                    ["2026-12-01", "Acme", f"Role {url[-1]}", "Springfield", url, "x", status, ""]
                )

    return write
