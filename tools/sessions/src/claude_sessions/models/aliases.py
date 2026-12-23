"""Which ranked model each Claude alias stands for today, so it takes that model's row.

Add a line here when a newer model takes over an alias; tests/models/test_aliases.py fails
while an entry has no row in refdocs/model-ranking.md.
"""

from claude_sessions.models.ranking import SAME_MODEL_SUFFIX, Ranking
from claude_sessions.models.ref import ModelRef, Source

ALIAS_IDS = {
    "fable": "claude-fable-5-2",
    "opus": "claude-opus-5-6",
    "sonnet": "claude-sonnet-5-6",
    "haiku": "claude-haiku-5-5",
}
# Names that stand for no one model, so they have no row and no tier.
NAMES_NO_MODEL = ("default", "best", "opusplan")


def ranked_as(ref: ModelRef, ranking: Ranking) -> str | None:
    """The id of ref's row in the ranking table, or None when it has none."""
    name = ref.model or ""
    if ref.source is Source.CLAUDE:
        name = SAME_MODEL_SUFFIX.sub("", name)
        name = ALIAS_IDS.get(name, name)
        return name if name in ranking.tiers else None
    # tier_of never gives a local model a cloud model's row.
    return name if ranking.tier_of(ref) is not None else None
