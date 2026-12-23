"""The limits of an agent that isn't Claude: some of Signal's own tools run without a card, as
Claude's settings allow them for a Claude manager."""

import dataclasses

from claude_sessions.roles.limits import OTHER_LIMITS, RoleLimits, limits_for

CARD_FREE_TOOLS = ("report_progress", "wait_for", "cancel_wait", "start_helper")
CARD_FREE_LIMITS = dataclasses.replace(
    OTHER_LIMITS, auto_approved=tuple(f"mcp__sessions__{tool}" for tool in CARD_FREE_TOOLS)
)


def limits_outside_claude(role: str | None) -> RoleLimits:
    """limits_for(role), with CARD_FREE_LIMITS for a manager or a plain session."""
    limits = limits_for(role)
    return CARD_FREE_LIMITS if limits is OTHER_LIMITS else limits
