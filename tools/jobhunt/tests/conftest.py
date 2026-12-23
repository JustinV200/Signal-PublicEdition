"""Test fixtures: point jobhunt's paths at a tmp folder so no test touches real config or notes.

No test reaches the network or the real systemd unit folder.
"""

import json
import sys
import urllib.request

import pytest

from jobhunt_tool import paths
from jobhunt_tool.one_pc import claim
from jobhunt_tool.schedule import timer
from jobhunt_tool.settings import model as settings_model


@pytest.fixture
def tmp_paths(tmp_path, monkeypatch):
    """Redirect every path constant under tmp_path; returns tmp_path.

    On Linux the tmp PC holds a claim, so runs may start as they do on Windows.
    """
    monkeypatch.setattr(paths, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(paths, "TOOL_DIR", tmp_path / "tools" / "jobhunt")
    monkeypatch.setattr(paths, "CONFIG_PATH", tmp_path / "config.toml")
    monkeypatch.setattr(paths, "NOTES_PATH", tmp_path / "run-notes.jsonl")
    monkeypatch.setattr(paths, "ATTACH_DIR", tmp_path / "attachments")
    monkeypatch.setattr(paths, "APPLICATIONS_PATH", tmp_path / "applications.csv")
    monkeypatch.setattr(paths, "PROFILE_PATH", tmp_path / "profile.md")
    monkeypatch.setattr(paths, "QUESTIONS_PATH", tmp_path / "questions.jsonl")
    monkeypatch.setattr(paths, "STATE_DIR", tmp_path / "state")
    monkeypatch.setattr(paths, "QUESTIONS_LOCK", tmp_path / "state" / "questions.lock")
    monkeypatch.setattr(paths, "BRIEF_STATE_DIR", tmp_path / "brief")
    monkeypatch.setattr(paths, "LOGS_DIR", tmp_path / "logs")
    monkeypatch.setattr(paths, "JOB_SEARCH_DIR", tmp_path / "life" / "areas" / "job-search")
    if sys.platform != "win32":
        monkeypatch.setattr(claim, "machine_id", lambda: "test-pc")
        (tmp_path / "state").mkdir()
        (tmp_path / "state" / "runner.json").write_text(
            json.dumps({"v": 1, "machine": "test-pc"}), encoding="utf-8"
        )
    return tmp_path


APPLICANT_TOML = '[applicant]\naccount_email = "sam@example.com"\nbase_resume = "base.docx"\n'
RUN_TOML = (
    '[run]\nlocations = ["Springfield"]\nroles = ["software engineer"]\n'
    'field = "nursing"\nlevel = "any"\nsources = ["web-search"]\n'
)


@pytest.fixture
def applicant(tmp_paths):
    """A tmp config.toml holding the values a run needs."""
    (tmp_paths / "config.toml").write_text(APPLICANT_TOML + RUN_TOML, encoding="utf-8")


@pytest.fixture(autouse=True)
def no_real_machine(tmp_path_factory, monkeypatch) -> None:
    """Tmp folders for units and timer stamps, and any real web request fails."""
    monkeypatch.setattr(timer, "UNIT_DIR", tmp_path_factory.mktemp("units"))
    monkeypatch.setattr(timer, "STAMP_DIR", tmp_path_factory.mktemp("stamps"))

    def refuse(*_args, **_kwargs):
        raise AssertionError("a test tried to reach the network")

    monkeypatch.setattr(urllib.request, "urlopen", refuse)


@pytest.fixture(autouse=True)
def no_model_ceiling(monkeypatch) -> None:
    """Never read the owner's real model ceiling (tests that want one set their own)."""
    monkeypatch.setattr(settings_model, "CEILING_FILE", None)
