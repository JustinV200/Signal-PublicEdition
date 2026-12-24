"""full_spec: a launch with everything the agent's record says about it."""

import dataclasses
from typing import TYPE_CHECKING

from claude_sessions.agents import LaunchSpec
from claude_sessions.daemon.session.record import AgentRole, SessionRecord
from claude_sessions.daemon.session.room_policy import name_is_room_text, stored_room_policy
from claude_sessions.daemon.session.work import REVIEW_JOB
from claude_sessions.roles import REVIEWER_HELPER_ROLE

if TYPE_CHECKING:
    from claude_sessions.daemon.session.managed import ManagedSession


def full_spec(session: "ManagedSession", spec: LaunchSpec, instructions: str | None) -> LaunchSpec:
    """`spec` with the role, limits and prompt parts of this agent.

    Every launch (create, resume, restart, clear) takes the role from the record, so main
    always gets its prompt and tool limits whichever path started it. A room agent's tool
    limits come from its stored policy, so a resume can't loosen them. A name that may be a
    room member's words is left out.

    Args:
        session: The agent.
        spec: Where and how to launch.
        instructions: The owner's, for a named manager; else None.
    """
    record = session.record
    return dataclasses.replace(
        spec,
        role=_launch_role(record),
        agent_id=record.id,
        name="" if name_is_room_text(record) else record.name or record.repo_name,
        room=stored_room_policy(record),
        job=record.work.job,
        instructions=instructions,
        listed_commands=session.told_commands,
    )


def _launch_role(record: SessionRecord) -> str:
    """The role an agent launches with: a reviewing helper has its own limits."""
    is_reviewer = record.role is AgentRole.HELPER and record.work.job == REVIEW_JOB
    return REVIEWER_HELPER_ROLE if is_reviewer else record.role.value
