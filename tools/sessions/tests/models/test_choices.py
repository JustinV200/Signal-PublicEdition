"""Tests for reading the model settings file."""

import json
from pathlib import Path

import pytest

from claude_sessions.models import ModelChoices, Source, load_choices
from claude_sessions.models.abliterated import AbliteratedSettings
from claude_sessions.models.choices import Trial

SAMPLE = Path(__file__).parents[1] / "data" / "model-settings-sample.json"

ONLY_CLAUDE = {Source.CLAUDE: True, Source.CODEX: False, Source.LOCAL: False}


def test_missing_file_is_todays_defaults(model_settings) -> None:
    choices = load_choices()

    assert choices == ModelChoices()
    assert (choices.style, choices.sources, choices.usage_cap) == ("balanced", ONLY_CLAUDE, None)


@pytest.mark.parametrize(
    "content",
    [b"", b'{"version": 1, "style": "sav', b"[1]", b'{"version": 2, "style": "saver"}', b"\xff"],
)
def test_unreadable_file_is_claude_only(model_settings, content) -> None:
    model_settings.write_bytes(content)

    assert load_choices() == ModelChoices()


def test_one_bad_field_keeps_the_rest(model_settings) -> None:
    trial = {"model": "local/example:0.6b", "passed_on": "2027-01-25"}
    model_settings.write_text(
        json.dumps(
            {
                "version": 1,
                "style": "fastest",
                "sources": {"claude": "no", "codex": True, "local": "yes"},
                "usage_cap": 80,
                "roles": {"building": "local/..", "reviewing": "opus"},
                "trials": {"building": trial, "design": {"model": "x"}},
                "local": {"base_url": "http://127.0.0.1:8080"},
            }
        ),
        encoding="utf-8",
    )

    choices = load_choices()

    assert choices.style == "balanced"
    assert choices.sources == {Source.CLAUDE: True, Source.CODEX: True, Source.LOCAL: False}
    assert choices.usage_cap == 80
    assert (choices.roles["building"], choices.roles["reviewing"]) == (None, "opus")
    assert list(choices.trials) == ["building"]
    assert choices.trials["building"].model == trial["model"]
    assert choices.local.base_url == "http://127.0.0.1:8080"


def test_reads_what_the_console_wrote() -> None:
    # The console's writer test compares its output with this same file.
    choices = load_choices(SAMPLE)

    assert (choices.style, choices.usage_cap) == ("saver", 50)
    assert choices.sources == {Source.CLAUDE: True, Source.CODEX: False, Source.LOCAL: True}
    assert choices.roles == {
        "orchestration": "opus",
        "planning": "fable",
        "building": "local/example-27b",
        "reviewing": "sonnet",
        "design": "haiku",
    }
    assert choices.trials == {"building": Trial("local/example-27b", "2027-01-25")}
    assert choices.local.base_url == "http://127.0.0.1:1234"
    assert choices.abliterated == AbliteratedSettings()


def test_a_pick_is_kept_as_records_store_it(tmp_path) -> None:
    path = tmp_path / "s.json"
    roles = {"building": " LOCAL/x ", "design": "\u200blocal/x"}
    trials = {"building": {"model": "Local/x", "passed_on": "d"}}
    path.write_text(json.dumps({"version": 1, "roles": roles, "trials": trials}), "utf-8")

    choices = load_choices(path)
    assert choices.roles["building"] == "local/x" and choices.roles["design"] is None
    assert choices.trials["building"].model == "local/x"
