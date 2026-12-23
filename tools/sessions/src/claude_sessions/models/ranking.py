"""The model ranking table (refdocs/model-ranking.md): each model's tier, 1 the strongest.

Read from the main checkout, where the console edits it. Without the file only the fixed
Claude order is known.
"""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from claude_sessions.models.model_ceiling import FAMILY_TIERS, main_checkout
from claude_sessions.models.ref import ModelRef, Source

logger = logging.getLogger(__name__)

_MAIN = main_checkout(Path(__file__).resolve())
RANKING_FILE = _MAIN / "refdocs" / "model-ranking.md" if _MAIN else None
# The fixed Claude order on the table's scale, for a family the table doesn't list.
CLAUDE_ORDER = {"fable": 1, "mythos": 1, "opus": 2, "sonnet": 3, "haiku": 4}
CLAUDE_ID_START = "claude-"
# A context-window tag ("[1m]") or a release date names the same model as the id without it.
SAME_MODEL_SUFFIX = re.compile(r"(-\d{8})?(\[[^\]]*\])?$")
# "| Model id | Provider | Tier | Reason | Source | Status |" split on "|": the cell before
# the id is empty.
ID_CELL, TIER_CELL, STATUS_CELL = 1, 3, 6
AGENT_RANKED = "agent-ranked"
# Ids of Claude and Codex models: a local server's model of the same name is another model.
CLOUD_ID_STARTS = (CLAUDE_ID_START, "gpt-", "codex-")
OPEN_WEIGHT_START = "gpt-oss"  # OpenAI's, but it runs locally.


def _is_anothers_row(ref: ModelRef, name: str) -> bool:
    """Whether the row called `name` belongs to a cloud model while ref is a local one."""
    if ref.source is not Source.LOCAL or name.startswith(OPEN_WEIGHT_START):
        return False
    return name.startswith(CLOUD_ID_STARTS)


@dataclass(frozen=True)
class Ranking:
    """The tiers of the listed model ids, and which of them the owner hasn't confirmed."""

    tiers: Mapping[str, int] = field(default_factory=dict)
    agent_ranked: frozenset[str] = frozenset()

    def is_agent_ranked(self, ref: ModelRef) -> bool:
        """Whether the model's own row is an agent's ranking (a Claude alias has no row)."""
        name = ref.model or ""
        if ref.source is Source.CLAUDE:
            name = SAME_MODEL_SUFFIX.sub("", name)
        return name in self.agent_ranked and not _is_anothers_row(ref, name)

    def tier_of(self, ref: ModelRef) -> int | None:
        """The model's tier, or None when it has none.

        A Claude alias takes its family's best listed tier. A Claude id without a row is taken
        for an older version and sits one tier below that. Other models need their own row,
        and a local one never takes a Claude or Codex model's.
        """
        name = ref.model or ""
        if ref.source is Source.CLAUDE:
            name = SAME_MODEL_SUFFIX.sub("", name)
        if _is_anothers_row(ref, name):
            return None
        if name in self.tiers:
            return self.tiers[name]
        if ref.source is not Source.CLAUDE:
            return None
        family = next((f for f, _ in FAMILY_TIERS if f in name.lower()), None)
        if family is None:
            return None
        listed = [
            tier
            for model, tier in self.tiers.items()
            if model.startswith(CLAUDE_ID_START) and family in model
        ]
        if not listed:
            return CLAUDE_ORDER[family]
        is_older_id = name.startswith(CLAUDE_ID_START)
        return min(listed) + (1 if is_older_id else 0)


def read_ranking(path: Path | None) -> Ranking:
    """The table in `path`; an empty Ranking (the fixed Claude order) when it can't be read."""
    if path is None:
        return Ranking()
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, ValueError) as error:
        logger.warning("%s: can't read it (%s); using the fixed Claude order", path.name, error)
        return Ranking()
    rows = [row for line in text.splitlines() if (row := _row(line)) is not None]
    return Ranking(
        {model: tier for model, tier, _ in rows},
        frozenset(model for model, _, status in rows if status == AGENT_RANKED),
    )


def _row(line: str) -> tuple[str, int, str] | None:
    """(id, tier, status) of one table row; None for any other line, headers included."""
    cells = [cell.strip() for cell in line.split("|")]
    if len(cells) <= TIER_CELL or cells[0] or not cells[TIER_CELL].isdecimal():
        return None
    # The id is the cell's first word: a name may follow it in brackets.
    words = cells[ID_CELL].replace("`", "").replace("(?)", "").split()
    status = cells[STATUS_CELL] if len(cells) > STATUS_CELL else ""
    return (words[0], int(cells[TIER_CELL]), status) if words else None
