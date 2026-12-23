"""build_tree: the daemon's agents as one tree, main first, then its managers (spec 7.1-7.2).

Adopted sessions count as managers. Each node carries its read-only subagents
(daemon.tree.subagents). Managers are ordered by daemon.tree.order (pinned first, then
latest interaction) and each carries its activity roll-up (daemon.tree.activity).
"""

import time
from collections.abc import Callable, Iterable
from typing import Any

from claude_sessions.daemon.session import AgentRole, ManagedSession, agent_node
from claude_sessions.daemon.tree.activity import ACTIVE, activity_of
from claude_sessions.daemon.tree.order import order_managers
from claude_sessions.daemon.tree.subagents import REGISTRY

# An agent id -> its open waits (daemon.waits views), shown on its node.
WaitsOf = Callable[[str], list[dict[str, Any]]]


def build_tree(
    sessions: Iterable[ManagedSession], waits_of: WaitsOf, now: float | None = None
) -> dict[str, Any]:
    """Arrange every agent into the tree.

    Args:
        sessions: Every managed session the daemon knows.
        waits_of: Each agent's open waits.
        now: The current time (epoch s) for the activity roll-up; default: the system clock.

    Returns:
        {"main": main's node or None, "managers": every other agent's node, pinned first
        (in pin order), then latest interaction first}. Nodes are
        daemon.session.agent_node shapes plus "subagents"; a manager's also has "activity"
        and "idle_since" (main's are None).
    """
    sessions = list(sessions)
    REGISTRY.retain({session.record.id for session in sessions})  # Removed agents' subagents go.
    main: ManagedSession | None = None
    others: list[ManagedSession] = []
    for session in sessions:
        if session.record.role is AgentRole.MAIN:
            main = session
        elif session.record.role is not AgentRole.ROOM_AGENT:  # Room agents stay off the tree.
            others.append(session)
    now = time.time() if now is None else now
    nodes = [_node(session, waits_of, now) for session in _with_helpers(others)]
    # A manager waiting for a helper is idle but not done: it must not be closed for it.
    waiting = {s.record.parent for s in others if s.record.work.is_open}
    nodes = [
        {**node, "activity": ACTIVE, "idle_since": None} if node["id"] in waiting else node
        for node in nodes
    ]
    return {
        "main": _node(main, waits_of, None) if main is not None else None,
        "managers": nodes,
    }


def _with_helpers(sessions: list[ManagedSession]) -> list[ManagedSession]:
    """The managers in their order, each followed by its helpers, oldest first."""
    ids = {session.record.id for session in sessions}
    helpers = sorted(
        (s for s in sessions if s.record.role is AgentRole.HELPER and s.record.parent in ids),
        key=lambda s: s.record.created_at,
    )
    listed: list[ManagedSession] = []
    for session in order_managers([s for s in sessions if s not in helpers]):
        listed.append(session)
        listed += [s for s in helpers if s.record.parent == session.record.id]
    return listed


def _node(session: ManagedSession, waits_of: WaitsOf, now: float | None) -> dict[str, Any]:
    """The agent's node with its open waits and subagents (read-only; shown under it).

    Managers (now given) also get their activity roll-up; main's is None, never rolled up.
    """
    node = agent_node(session, waits_of(session.record.id))
    node = {**node, "subagents": REGISTRY.nodes(session)}
    if now is None:
        return {**node, "activity": None, "idle_since": None}
    return {**node, **activity_of(node, session.record.updated_at, now)}
