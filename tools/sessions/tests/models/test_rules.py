"""Tests for the fixed rules every launch passes."""

import pytest

from claude_sessions.models import (
    Launch,
    ModelChoices,
    ModelRefused,
    Ranking,
    RuleInputs,
    Source,
    check_launch,
    parse_ref,
)
from claude_sessions.models.model_ceiling import TIERS, clamp_model

ALL_ON = ModelChoices(sources=dict.fromkeys(Source, True))
RANKING = Ranking({"claude-opus-5-6": 2, "claude-sonnet-5-6": 3, "big": 1, "same": 3, "small": 5})
ALIASES = [None, "default", "best", "haiku", "sonnet", "opus", "opus[1m]", "fable", "unknown"]


def _check(model: str | None, choices: ModelChoices, ceiling: str | None):
    inputs = RuleInputs(choices, RANKING, ceiling)
    return check_launch(Launch(parse_ref(model), "manager"), inputs)


@pytest.mark.parametrize("ceiling", [None, *TIERS])
@pytest.mark.parametrize("alias", ALIASES)
def test_defaults_match_clamp_model(alias, ceiling) -> None:
    assert _check(alias, ModelChoices(), ceiling) == clamp_model(alias, ceiling)


@pytest.mark.parametrize(
    ("model", "sources", "words"),
    [
        (
            "local/example:0.6b",
            ModelChoices().sources,
            "Local models are off in Settings > Models.",
        ),
        ("codex/same", ModelChoices().sources, "Codex is off in Settings > Models."),
        ("opus", dict.fromkeys(Source, False), "Claude is off in Settings > Models."),
    ],
)
def test_source_off_refused(model, sources, words) -> None:
    with pytest.raises(ModelRefused) as refusal:
        _check(model, ModelChoices(sources=sources), None)

    assert str(refusal.value) == words


def test_codex_over_or_without_tier_under_ceiling_refused() -> None:
    for model in ("codex/big", "codex/unlisted"):
        with pytest.raises(ModelRefused):
            _check(model, ALL_ON, "sonnet")
    for model, ceiling in (("codex/same", "sonnet"), ("codex/small", "sonnet")):
        assert _check(model, ALL_ON, ceiling).model == model.removeprefix("codex/")
    # No ceiling lets any Codex model run, and a ceiling never stops a local one.
    assert _check("codex/unlisted", ALL_ON, None).model == "unlisted"
    assert _check("local/big", ALL_ON, "haiku").model == "big"
