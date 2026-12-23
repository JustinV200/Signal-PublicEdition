"""Tests for the run model: the configured model per run, capped at the model ceiling."""

import json
from pathlib import Path

import pytest

from mail_digest.assignment_check.reader import READER_LOCKDOWN
from mail_digest.claude import DIGEST_LOCKDOWN, build_command
from mail_digest.models import pick, with_run_model

LOCKDOWNS = {"digest": DIGEST_LOCKDOWN, "checker": READER_LOCKDOWN}


@pytest.mark.parametrize(
    ("toml", "role", "ceiling", "expected"),
    [
        ("digest = 'opus'", "digest", None, "opus"),
        (None, "digest", None, "sonnet"),
        ("checker = 'opus'", "checker", "sonnet", "sonnet"),
        ("digest = 'default'", "digest", None, None),
        ("digest = 'Bad Name!'", "digest", None, "sonnet"),
    ],
)
def test_run_reads_its_configured_model(tmp_path, monkeypatch, toml, role, ceiling, expected):
    models = tmp_path / "mail-digest.toml"
    if toml:
        models.write_text(f"[models]\n{toml}\n", encoding="utf-8")
    ceiling_file = tmp_path / "model-ceiling.json"
    if ceiling:
        ceiling_file.write_text(json.dumps({"version": 1, "highest": ceiling}), encoding="utf-8")
    monkeypatch.setattr(pick, "MODELS_PATH", models)
    monkeypatch.setattr(pick, "CEILING_FILE", ceiling_file)

    argv = build_command(Path("claude.exe"), "{}", (), with_run_model(LOCKDOWNS[role], role))

    assert (argv[argv.index("--model") + 1] if "--model" in argv else None) == expected
