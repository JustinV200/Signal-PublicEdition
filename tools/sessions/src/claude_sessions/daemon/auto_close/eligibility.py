"""close_blocker: whether a manager may be closed by the daemon (pure; no I/O).

Closing keeps the worktree and branch and is undoable, but only a manager with nothing
open is ever offered. Reported progress is deliberately not a fact here: a manager that
reported 40% but has nothing open is eligible, while unlanded or uncommitted work,
pins, approvals, questions and open waits always block.
"""

from dataclasses import dataclass

INACTIVE = "inactive"


@dataclass(frozen=True)
class CloseFacts:
    """What the closer knows about one manager node.

    Attributes:
        role: The node's role ("manager", "adopted" or "main").
        is_scratch: A scratch manager (kept out of auto-close).
        is_pinned: The owner pinned it.
        activity: The tree's roll-up: "active", "inactive" or None.
        inactive_for_s: How long the closer has seen it inactive.
        has_worktree: It runs in its own worktree.
        is_dirty: Uncommitted changes there; None when it has no worktree or git failed.
        unlanded_commits: Commits not on the default branch; None as for is_dirty.
        has_pending_approval: A tool call waits for the owner.
        is_asking: It asked a question that is unanswered.
        open_waits: Waits it still has on the scheduler.
        brief_waits: Open brief waits it logged; None when the brief couldn't be read.
        is_private: A private job: closing it would log its name to the brief.
        is_named: The owner set it up by name, so it stays until they remove it.
    """

    role: str
    is_scratch: bool
    is_pinned: bool
    activity: str | None
    inactive_for_s: float
    has_worktree: bool
    is_dirty: bool | None
    unlanded_commits: int | None
    has_pending_approval: bool
    is_asking: bool
    open_waits: int
    brief_waits: int | None
    is_private: bool = False
    is_named: bool = False


def close_blocker(facts: CloseFacts, threshold_s: float) -> str | None:
    """None when the manager may be closed; else the first reason it may not.

    Args:
        facts: The manager's facts.
        threshold_s: How long it must have been inactive.

    Returns:
        One of "not a manager", "private", "named", "scratch", "pinned", "active",
        "inactive for less than the threshold", "needs the owner", "open waits", "unlanded work",
        checked in that order.
    """
    if facts.role != "manager":
        return "not a manager"
    if facts.is_private:
        return "private"
    if facts.is_named:
        return "named"
    if facts.is_scratch:
        return "scratch"
    if facts.is_pinned:
        return "pinned"
    if facts.activity != INACTIVE:
        return "active"
    if facts.inactive_for_s < threshold_s:
        return "inactive for less than the threshold"
    if facts.has_pending_approval or facts.is_asking or facts.brief_waits != 0:
        return "needs the owner"
    if facts.open_waits:
        return "open waits"
    # Unknown (None) counts as unfinished: a failed git check never closes anything.
    if facts.has_worktree and (facts.is_dirty is not False or facts.unlanded_commits != 0):
        return "unlanded work"
    return None
