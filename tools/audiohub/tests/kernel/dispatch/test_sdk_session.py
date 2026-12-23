"""Tests for sdk_session.session_options: the dispatcher's model is capped at the ceiling."""

import json

import pytest

from audiohub.kernel.dispatch import sdk_session


@pytest.mark.parametrize(
    ("asked", "ceiling", "model"),
    [
        ("opus", None, "opus"),
        ("opus", "sonnet", "sonnet"),
        ("haiku", "sonnet", "haiku"),
        ("default", None, None),
    ],
)
def test_session_options_caps_the_model(tmp_path, monkeypatch, asked, ceiling, model):
    ceiling_file = tmp_path / "model-ceiling.json"
    if ceiling:
        ceiling_file.write_text(json.dumps({"version": 1, "highest": ceiling}), encoding="utf-8")
    monkeypatch.setattr(sdk_session, "CEILING_FILE", ceiling_file)

    assert sdk_session.session_options(asked, "system").model == model
