"""What an abliterated model may call: the role's limits, cut to reading.

The tool gate (agents/tool_gate.py) asks limits_now() on every call, never once at launch, so
turning an opt-in off reaches a running agent. The same limits shape the agent's config at
launch, so turning one on takes effect at the next start.
"""

from typing import TYPE_CHECKING

from claude_sessions.models.abliterated.names import (
    HELPER_JOBS,
    HELPER_ROLE_NAMES,
    ROOM_ROLE_NAMES,
)
from claude_sessions.models.abliterated.settings import AbliteratedSettings
from claude_sessions.models.choices import load_choices
from claude_sessions.roles.limits import ASK_TOOL, RoleLimits

if TYPE_CHECKING:
    from claude_sessions.agents.adapter import LaunchSpec

# No Grep (it returns .env contents) and no shell. A list of allowed names, so a tool
# added later is refused.
READING_TOOLS = ("Read", "Glob", ASK_TOOL)


def limits_now(spec: "LaunchSpec", base: RoleLimits) -> RoleLimits:
    """`base` for a normal model; the reduced limits for an abliterated one.

    The settings are read at this call. Unreadable ones opt nobody in.

    Args:
        spec: The launch; `model` is the bare local id.
        base: The role's limits for a normal model.
    """
    settings = load_choices().abliterated
    if not (spec.is_abliterated or f"local/{spec.model}" in settings.marked):
        return base
    return abliterated_limits(base, spec.role, spec.job, settings)


def abliterated_limits(
    base: RoleLimits, role: str | None, job: str | None, settings: AbliteratedSettings
) -> RoleLimits:
    """`base` when the owner opted this role or job in; else only those of READING_TOOLS
    that base allows. A room never gets more than reading, and nothing while `rooms` is off.
    """
    is_room = role in ROOM_ROLE_NAMES
    if not is_room and is_opted_in(role, job, settings):
        return base
    tools = () if is_room and not settings.rooms else READING_TOOLS
    allowed = tuple(tool for tool in tools if base.is_allowed(tool))
    return RoleLimits(
        allowed=allowed,
        refused=base.refused,
        auto_approved=tuple(tool for tool in base.auto_approved if tool in allowed),
        owner_asked=base.owner_asked,
        builtin_tools=allowed,
    )


def is_opted_in(role: str | None, job: str | None, settings: AbliteratedSettings) -> bool:
    """Whether the owner gave this role, or this helper job, its normal tools."""
    if role in ("main", "manager"):
        return role in settings.write_roles
    return role in HELPER_ROLE_NAMES and job in HELPER_JOBS and job in settings.write_roles
