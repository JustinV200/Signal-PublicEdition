"""Activity roll-up: whether a manager is active or inactive, for Home's close controls (plan H1).

Inactive means finished and quiet: idle or stopped, with no turn, queue, approval, running
subagent, wait about to fire, needs_owner flag or switch of models. An error is never
inactive (it should be seen, not swept away). Anything unreadable counts as active, so
nothing we can't read is offered for closing.
"""

from typing import Any

from claude_sessions.daemon.session import HoldPhase
from claude_sessions.daemon.tree.subagents import STATE_RUNNING
from claude_sessions.text import format_local_time

# A time wait due within this long (or overdue) keeps its manager active. Why 15 min: CI,
# PR-review and mail-poll waits recheck every 5-10 minutes, so one full poll cycle never
# reads Inactive between checks, while a wait due tomorrow doesn't keep a finished manager
# active all night. Event waits have no time and can fire any second, so they always count.
ABOUT_TO_FIRE_S = 15 * 60
# A subagent marked running counts only if heard from this recently: one killed by a daemon
# restart is never marked finished by Claude Code and would keep its manager active forever.
STALE_SUBAGENT_S = 30 * 60
ACTIVE, INACTIVE = "active", "inactive"
QUIET_STATES = frozenset({"idle", "stopped"})
SWITCHING_STATES = frozenset(HoldPhase)


def activity_of(node: dict[str, Any], updated_at: float, now: float) -> dict[str, Any]:
    """The roll-up for one manager node.

    Args:
        node: The manager's node (agent_node shape plus "subagents" and "waits").
        updated_at: The record's last change (epoch s).
        now: The current time (epoch s).

    Returns:
        {"activity": "active" | "inactive", "idle_since": local time or None}; idle_since
        is the later of the last state change and the newest subagent activity, and is
        set only when inactive. (shortcut: a rename or progress report also moves
        updated_at; fine, upgrade if it ever confuses.)
    """
    try:
        is_quiet = (
            node["state"] in QUIET_STATES
            and node["turn_id"] is None
            and node["queued_count"] == 0
            and node["pending_approval"] is None
            and node["needs_owner_at"] is None
            and not has_running_subagent(node, now)
            and not has_wait_about_to_fire(node, now)
            and (node.get("model_switch") or {}).get("state") not in SWITCHING_STATES
        )
    except KeyError:
        is_quiet = False  # Fail safe: never offer to close what we can't read.
    if not is_quiet:
        return {"activity": ACTIVE, "idle_since": None}
    seen = [sub.get("seen_at", 0.0) for sub in node.get("subagents", [])]
    return {"activity": INACTIVE, "idle_since": format_local_time(max([updated_at, *seen]))}


def is_subagent_running(sub: dict[str, Any], is_live: bool, now: float) -> bool:
    """Whether one subagent counts as running: marked so, its manager live, heard from lately."""
    return (
        sub["state"] == STATE_RUNNING
        and is_live
        and now - sub.get("seen_at", 0.0) < STALE_SUBAGENT_S
    )


def has_running_subagent(node: dict[str, Any], now: float) -> bool:
    """Whether any subagent of the node counts as running (see is_subagent_running)."""
    return any(is_subagent_running(sub, node["is_live"], now) for sub in node["subagents"])


def has_wait_about_to_fire(node: dict[str, Any], now: float) -> bool:
    """Whether any open wait has no known time, or is due within ABOUT_TO_FIRE_S (or overdue)."""
    return any(
        wait["next_check_at"] is None or wait["next_check_at"] - now <= ABOUT_TO_FIRE_S
        for wait in node["waits"]
    )
