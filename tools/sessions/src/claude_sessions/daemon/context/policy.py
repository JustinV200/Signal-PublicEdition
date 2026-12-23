"""The context rules of spec 7.1 and 7.2: when an agent is compacted, and when it is cleared.

Pure: given an agent's role, its context use and how often it has been
compacted, say what to do. ContextKeeper (keeper.py) applies the answer.
"""

from enum import StrEnum

from claude_sessions.config import Settings
from claude_sessions.daemon.session import AgentRole


class ContextAction(StrEnum):
    """What context management does to an agent."""

    NONE = "none"
    COMPACT = "compact"
    CLEAR = "clear"  # Through a handoff doc (handoff.py).


def decide_action(
    role: AgentRole, ctx_pct: float | None, compaction_count: int, settings: Settings
) -> ContextAction:
    """What to do about an agent's context.

    Main compacts at settings.main_compact_pct and is never cleared here: it
    clears itself when it judges a task is done (7.1), or the owner presses
    Clear. A manager (adopted sessions count as managers) compacts at
    settings.manager_compact_pct, and once it has compacted
    settings.max_compactions times, the next compaction becomes a clear.

    Args:
        role: The agent's role.
        ctx_pct: Its context use in percent, or None when unknown.
        compaction_count: How many times it was compacted since its last clear.
        settings: The thresholds.

    Returns:
        The action; NONE below the threshold or when ctx_pct is unknown.
    """
    if ctx_pct is None:
        return ContextAction.NONE
    # A room run is one turn with a bounded prompt, so there is nothing to keep.
    if role in (AgentRole.ROOM_AGENT, AgentRole.ROOM_REQUEST):
        return ContextAction.NONE
    if role is AgentRole.MAIN:
        is_full = ctx_pct >= settings.main_compact_pct
        return ContextAction.COMPACT if is_full else ContextAction.NONE
    if ctx_pct < settings.manager_compact_pct:
        return ContextAction.NONE
    if compaction_count >= settings.max_compactions:
        return ContextAction.CLEAR
    return ContextAction.COMPACT
