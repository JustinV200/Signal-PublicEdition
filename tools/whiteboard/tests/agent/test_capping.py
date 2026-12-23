"""Whiteboard Claude starts run on their configured model, capped at the model ceiling."""

import json

import pytest

from whiteboard.agent import PermissionRouter
from whiteboard.agent.models import capping
from whiteboard.agent.sdk_session import build_options
from whiteboard.agent.triage import one_shot_options

BUILDERS = {
    "board": lambda model, tmp: build_options(model, tmp, PermissionRouter(lambda q: False)),
    "one_shot": lambda model, tmp: one_shot_options(model, "prompt"),
}


@pytest.mark.parametrize("builder", list(BUILDERS))
@pytest.mark.parametrize(
    ("configured", "ceiling", "expected"),
    [
        ("opus", None, "opus"),
        ("opus", "sonnet", "sonnet"),
        ("haiku", "sonnet", "haiku"),
        ("default", None, None),
        ("", "sonnet", "sonnet"),  # no model named: the ceiling model
    ],
)
def test_board_calls_run_on_their_capped_model(
    tmp_path, monkeypatch, builder, configured, ceiling, expected
):
    ceiling_file = tmp_path / "model-ceiling.json"
    if ceiling:
        ceiling_file.write_text(json.dumps({"version": 1, "highest": ceiling}), encoding="utf-8")
    monkeypatch.setattr(capping, "CEILING_FILE", ceiling_file)

    assert BUILDERS[builder](configured, tmp_path).model == expected
