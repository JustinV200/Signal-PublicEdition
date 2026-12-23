"""TableDeps: what the daemon was built with, as services and ops read it off the manager.

A base of AgentTable, kept apart so agent_table.py stays about the agents themselves.
"""

from collections.abc import Callable
from pathlib import Path

from claude_sessions.agents import AgentAdapter
from claude_sessions.daemon.deps import ManagerDeps
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.questions import QuestionRouter
from claude_sessions.daemon.session import SessionError
from claude_sessions.daemon.throttled_mode import ThrottledMode
from claude_sessions.daemon.waits import WaitRegistry


class TableDeps:
    """Read-only access to the manager's dependencies."""

    _deps: ManagerDeps

    @property
    def adapter(self) -> AgentAdapter:
        """What runs the agents this daemon starts (the usage guard asks whether it spends)."""
        return self._deps.adapter

    @property
    def bus(self) -> EventBus:
        """The agents' event stream, for services that read replies off it."""
        return self._deps.bus

    @property
    def throttled_mode(self) -> ThrottledMode:
        """Fewer agents at once while it is on, and who waits (the throttled_mode op)."""
        return self._deps.throttled_mode

    @property
    def repo_roots(self) -> tuple[Path, ...]:
        """The folders agents may run in (ops that create worktrees check against them)."""
        return self._deps.repo_roots

    @property
    def state_dir(self) -> Path:
        """The daemon's state folder."""
        return self._deps.store.folder

    @property
    def clock(self) -> Callable[[], float]:
        """The daemon's clock (seconds since the epoch), for ops that compare times to the tree."""
        return self._deps.clock

    @property
    def questions(self) -> QuestionRouter:
        """The question routing the answer_question op acts on.

        Raises:
            SessionError: This daemon was built without it (only test harnesses are).
        """
        if self._deps.questions is None:
            raise SessionError("question routing isn't wired into this daemon")
        return self._deps.questions

    @property
    def waits(self) -> WaitRegistry:
        """Agents' waits on the scheduler, which the waits ops act on.

        Raises:
            SessionError: This daemon was built without them (only test harnesses are).
        """
        if self._deps.waits is None:
            raise SessionError("agent waits aren't wired into this daemon")
        return self._deps.waits
