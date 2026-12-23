"""The alias table: every alias has its row, and a long-context tag names the same model."""

from pathlib import Path

from claude_sessions.models import ModelRef, Source, read_ranking
from claude_sessions.models.aliases import ALIAS_IDS, NAMES_NO_MODEL, ranked_as

RANKING = read_ranking(Path(__file__).resolve().parents[4] / "refdocs" / "model-ranking.md")


def test_every_alias_has_a_ranking_row() -> None:
    from signal_modelchoice import MODEL_ALIASES

    assert set(ALIAS_IDS.values()) <= set(RANKING.tiers)
    named = {alias.removesuffix("[1m]") for alias in MODEL_ALIASES} - set(NAMES_NO_MODEL)
    assert named == set(ALIAS_IDS)


def test_1m_uses_the_same_row() -> None:
    rows = [ranked_as(ModelRef(Source.CLAUDE, name), RANKING) for name in ("opus", "opus[1m]")]

    assert rows == ["claude-opus-5-6", "claude-opus-5-6"]
    assert ranked_as(ModelRef(Source.CLAUDE, "opusplan"), RANKING) is None
    # A local server's model never takes a cloud model's row.
    assert ranked_as(ModelRef(Source.LOCAL, "claude-opus-5-6"), RANKING) is None
