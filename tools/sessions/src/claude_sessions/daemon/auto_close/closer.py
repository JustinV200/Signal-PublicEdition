"""AutoCloser: closes managers that have sat inactive with nothing open (spec: Home's Close).

A close is `manager.remove` with the worktree and branch kept, so it never deletes work and
the brief's undo (`resume_session`) brings the manager back. Eligibility is
`eligibility.close_blocker`; this module gathers the facts and acts.
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from typing import TYPE_CHECKING, Any

from claude_sessions.approvals import RunBrief, run_brief_command
from claude_sessions.daemon.auto_close.brief_entries import close_entry_argv, read_brief_waits
from claude_sessions.daemon.auto_close.eligibility import INACTIVE, CloseFacts, close_blocker
from claude_sessions.daemon.lifecycle.local_data import prune_closed
from claude_sessions.daemon.session import SessionError
from claude_sessions.repos.worktrees import WorktreeError, worktree_work

if TYPE_CHECKING:
    from claude_sessions.daemon.manager import SessionManager

logger = logging.getLogger(__name__)

SECONDS_PER_HOUR = 3600
ReadWaits = Callable[[], Awaitable[dict[str, int] | None]]


class AutoCloser:
    """Remembers when each manager first read inactive, and closes the eligible ones."""

    def __init__(
        self,
        manager: "SessionManager",
        clock: Callable[[], float] = time.time,
        read_waits: ReadWaits = read_brief_waits,
        run_brief: RunBrief = run_brief_command,
    ) -> None:
        """Configure the closer; tests pass a fake clock and fake brief functions."""
        self._manager = manager
        self._clock = clock
        self._read_waits = read_waits
        self._run_brief = run_brief
        # Agent id -> when a tick first saw it inactive. A restart resets it (only delays closes).
        self._inactive_since: dict[str, float] = {}

    async def prune(self) -> None:
        """Delete the local folders of closes too old to undo."""
        live = {session.record.id for session in self._manager.all_sessions()}
        await prune_closed(self._manager.state_dir, live, self._clock())

    async def tick(self, threshold_s: float) -> list[str]:
        """Close every eligible manager.

        Args:
            threshold_s: Inactive seconds before a manager may close.

        Returns:
            The ids closed.
        """
        candidates = self._candidates(threshold_s)
        if not candidates:
            return []
        brief_waits = await self._read_waits()
        closed = []
        for node in candidates:
            facts = await self._facts(node, brief_waits)
            blocker = close_blocker(facts, threshold_s)
            if blocker is None and await self._close(node, threshold_s):
                closed.append(node["id"])
            elif blocker not in (None, "active"):
                logger.debug("Not closing %s: %s", node["id"], blocker)
        return closed

    def _candidates(self, threshold_s: float) -> list[dict[str, Any]]:
        """Update the inactive-since clocks; return the inactive nodes past the time check."""
        now = self._clock()
        managers = self._manager.tree()["managers"]
        inactive = [node for node in managers if node["activity"] == INACTIVE]
        ids = {node["id"] for node in inactive}
        self._inactive_since = {i: t for i, t in self._inactive_since.items() if i in ids}
        for node in inactive:
            self._inactive_since.setdefault(node["id"], now)
        return [n for n in inactive if now - self._inactive_since[n["id"]] >= threshold_s]

    async def _facts(self, node: dict[str, Any], brief_waits: dict[str, int] | None) -> CloseFacts:
        """Gather the node's facts; git runs in a thread and a failure leaves it unknown."""
        is_dirty = unlanded = None
        if node["worktree"]:
            try:
                work = await asyncio.to_thread(
                    worktree_work, node["worktree"], self._manager.repo_roots
                )
                is_dirty, unlanded = work.is_dirty, work.unlanded_commits
            except WorktreeError as error:
                logger.warning("Can't read %s's worktree: %s", node["id"], error)
        return CloseFacts(
            role=node["role"],
            is_scratch=bool(node["scratch"]),
            is_pinned=node["pinned"],
            activity=node["activity"],
            inactive_for_s=self._clock() - self._inactive_since[node["id"]],
            has_worktree=bool(node["worktree"]),
            is_dirty=is_dirty,
            unlanded_commits=unlanded,
            has_pending_approval=node["pending_approval"] is not None,
            is_asking=node["state"] == "asking",
            open_waits=len(node.get("waits", [])),
            brief_waits=None if brief_waits is None else brief_waits.get(node["id"], 0),
            is_private=node.get("is_private", False),
            is_named=node.get("named") is not None,
        )

    async def _close(self, node: dict[str, Any], threshold_s: float) -> bool:
        """Remove the manager (worktree kept), end its waits and log the decision."""
        agent_id, session_id = node["id"], node["claude_session_id"]
        if not session_id:
            return False  # Never ran a turn: nothing to resume, so leave it for the owner.
        if not self._still_inactive(agent_id):
            return False  # It woke up, or was pinned, while git was being read.
        await self._manager.remove(agent_id, can_undo=True)
        self._inactive_since.pop(agent_id, None)
        with contextlib.suppress(SessionError):  # A daemon built without waits has none to end.
            self._manager.waits.cancel_for_agent(agent_id)
        logger.info("Auto-closed manager %s (%s)", agent_id, node["name"])
        argv = close_entry_argv(node["name"], agent_id, session_id, threshold_s / SECONDS_PER_HOUR)
        try:
            await self._run_brief(argv)
        except Exception:
            logger.exception("Closed %s but couldn't log it to the brief", agent_id)
        return True

    def _still_inactive(self, agent_id: str) -> bool:
        """Whether the manager still reads inactive and unpinned right now."""
        return any(
            node["id"] == agent_id and node["activity"] == INACTIVE and not node["pinned"]
            for node in self._manager.tree()["managers"]
        )
