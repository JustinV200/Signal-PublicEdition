"""Claude's row of a pick: which model by job, size, Style and usage, and the sentence why.

Pure; pick.py asks it once the other rules have passed the job on.
"""

from typing import Literal

from claude_sessions.models.picks.usage_band import UNKNOWN_WORDS, Band
from claude_sessions.models.ranking import Ranking
from claude_sessions.models.ref import parse_ref

Job = Literal["orchestration", "planning", "building", "reviewing", "design"]
Size = Literal["small", "normal", "hard"]
Prefer = Literal["", "local", "best"]

SAVING_COLUMNS = ("lean", "tight")
# A today's model with no tier (Claude's own default) is taken to be as strong as this one.
UNTIERED_AS = "opus"
# Claude's model by row and column; None is what this start would use today.
# Columns: best; today (Balanced, plenty); lean (Balanced low or Saver plenty); tight (Saver low).
CLAUDE_TABLE = {
    "small": {"best": "sonnet", "today": None, "lean": "sonnet", "tight": "haiku"},
    "normal build": {"best": "opus", "today": None, "lean": "sonnet", "tight": "sonnet"},
    "other": {"best": "opus", "today": None, "lean": None, "tight": "opus"},
}


def claude_choice(
    work: tuple[Job, Size, Prefer],
    style: str,
    usage: tuple[Band, str],
    today: tuple[str | None, Ranking],
) -> tuple[str | None, str]:
    """(the Claude model, or None for today's, and why).

    Args:
        work: The job, its size and what was asked for in words.
        style: The owner's Style.
        usage: Claude's band, not used up, and its words.
        today: What this start would use without a pick, and the tiers to compare it by.
    """
    job, size, prefer = work
    level, words = usage
    column = _column(style, prefer, level)
    row = "small" if size == "small" else "other"
    if job == "building" and size == "normal":
        row = "normal build"
    subject = f"{size.capitalize()} {job} job"
    if prefer == "best":
        why = "Asked to use the best"
    elif column == "best":
        why = "Best style: the strongest model for this job"
    elif level is Band.LOW:
        why = f"{subject}, and {words}"
    elif column == "today":
        why = f"{style.capitalize()} style: today's model"
    else:
        why = f"{subject} in the {style.capitalize()} style"
    if words == UNKNOWN_WORDS:
        why = f"{why}, {words}"
    name = CLAUDE_TABLE[row][column]
    if name is not None and _keeps_today(name, column, prefer, today):
        name = None
    return name, f"{why}."


def _keeps_today(name: str, column: str, prefer: Prefer, today: tuple[str | None, Ranking]) -> bool:
    """Saving never moves to a stronger model, and "use the best" never to a weaker one."""
    model, ranking = today
    now = ranking.tier_of(parse_ref(model)) or ranking.tier_of(parse_ref(UNTIERED_AS))
    listed = ranking.tier_of(parse_ref(name))
    if column in SAVING_COLUMNS:
        return now >= listed  # A higher tier number is a weaker model.
    return prefer == "best" and now < listed


def _column(style: str, prefer: Prefer, level: Band) -> str:
    if "best" in (style, prefer):
        return "best"
    if style == "saver":
        return "tight" if level is Band.LOW else "lean"
    return "lean" if level is Band.LOW else "today"
