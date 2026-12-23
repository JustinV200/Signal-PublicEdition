"""Tests for reading the model ranking table."""

from pathlib import Path

import pytest

from claude_sessions.models import parse_ref, read_ranking

# This checkout's own copy, so the test reads the table as it is here.
REAL_TABLE = Path(__file__).parents[4] / "refdocs" / "model-ranking.md"


@pytest.mark.parametrize(
    ("model", "tier"),
    [
        ("local/claude-opus-5-6", None),
        ("local/gpt-6.2-sol", None),
        ("local/gpt-oss-120b", 4),  # OpenAI's open-weight model is a local one.
        ("local/example3", 5),
        ("codex/gpt-6.2-sol", 3),
    ],
)
def test_a_local_model_never_takes_a_cloud_models_row(tmp_path: Path, model, tier) -> None:
    rows = {"claude-opus-5-6": 2, "gpt-6.2-sol": 3, "gpt-oss-120b": 4, "example3": 5}
    table = tmp_path / "ranking.md"
    table.write_text(
        "".join(f"| {name} | x | {n} | r | s | agent-ranked |\n" for name, n in rows.items()),
        encoding="utf-8",
    )
    ranking = read_ranking(table)

    assert ranking.tier_of(parse_ref(model)) == tier
    assert ranking.is_agent_ranked(parse_ref(model)) is (tier is not None)


@pytest.mark.parametrize(
    ("model", "tier"),
    [
        ("claude-opus-5-6", 2),
        ("opus[1m]", 2),
        # An id without a row is an older version: one below the alias.
        ("claude-opus-4-1", 3),
        ("claude-sonnet-4-5", 4),
        # A context tag or a release date doesn't make it another model.
        ("claude-opus-5-6[1m]", 2),
        ("claude-haiku-5-5-20261001", 4),
        ("sonnet", 3),
        ("fable", 1),
        ("codex/gpt-6.2-sol", 3),
        # The row's cell holds a name in brackets after the id.
        ("codex/deepseek-flash", 5),
        ("codex/grok-build-0.1", 5),
    ],
)
def test_reads_the_real_table(model, tier) -> None:
    assert read_ranking(REAL_TABLE).tier_of(parse_ref(model)) == tier


def test_unknown_local_id_has_no_tier(tmp_path: Path) -> None:
    ranking = read_ranking(tmp_path / "missing.md")

    assert ranking.tier_of(parse_ref("local/example:0.6b")) is None
    # Without the file the fixed Claude order still holds.
    assert [ranking.tier_of(parse_ref(m)) for m in ("fable", "opus", "sonnet", "haiku")] == [
        1,
        2,
        3,
        4,
    ]
