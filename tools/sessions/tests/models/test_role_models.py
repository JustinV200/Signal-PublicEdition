"""Tests for the per-role models and the ceiling clamp on each Claude start."""

from pathlib import Path

import pytest

from claude_sessions.agents import LaunchSpec
from claude_sessions.agents.claude import build_options
from claude_sessions.models import launch_model
from claude_sessions.roles import role_prompt

SESSION_ID = "11111111-1111-4111-8111-111111111111"
CAPPED_OPUS = "asked for opus, capped at sonnet"


def _set_files(model_files, toml: str | None, ceiling: str | None) -> None:
    """Write models.toml and the ceiling file (None leaves the file missing)."""
    models_file, ceiling_file = model_files
    if toml is not None:
        models_file.write_text(f"[models]\n{toml}\n", encoding="utf-8")
    if ceiling is not None:
        ceiling_file.write_text(f'{{"version": 1, "highest": "{ceiling}"}}', encoding="utf-8")


@pytest.mark.parametrize(
    ("toml", "asked", "is_manager", "ceiling", "model", "words"),
    [
        (None, None, True, None, None, None),
        ("manager = 'opus'", None, True, None, "opus", None),
        ("manager = 'opus'", None, True, "sonnet", "sonnet", CAPPED_OPUS),
        (None, "fable", True, "opus", "opus", "asked for fable, capped at opus"),
        # Main ignores the manager setting.
        ("manager = 'opus'", None, False, None, None, None),
        # A bad value keeps its default.
        ("manager = 'Bad Name!'", None, True, None, None, None),
        # Default with a ceiling runs on the ceiling model.
        (None, None, True, "sonnet", "sonnet", "asked for the default model, capped at sonnet"),
    ],
)
def test_launch_model(model_files, toml, asked, is_manager, ceiling, model, words) -> None:
    _set_files(model_files, toml, ceiling)

    capped = launch_model(asked, is_manager)

    assert (capped.model, capped.words) == (model, words)


def test_build_options_caps_the_launch_model(model_files, tmp_path: Path) -> None:
    _set_files(model_files, None, "sonnet")
    spec = LaunchSpec(tmp_path, "opus", "default", session_id=SESSION_ID)

    options = build_options(spec, _allow)

    assert options.model == "sonnet"


@pytest.mark.parametrize(
    ("toml", "ceiling", "implementer", "limit"),
    [
        ("implementer = 'opus'", "sonnet", "sonnet", "sonnet"),
        (None, None, "sonnet", "no limit"),
    ],
)
def test_manager_prompt_names_the_implementer_model_and_ceiling(
    model_files, toml, ceiling, implementer, limit
) -> None:
    _set_files(model_files, toml, ceiling)

    prompt = role_prompt("manager", "m1")

    assert f'model "{implementer}"' in prompt
    assert f"Highest model agents may use: {limit}" in prompt


async def _allow(*_: object) -> None:
    """A can_use_tool stand-in; build_options only stores it."""
