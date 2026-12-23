"""CodexAdapter: an AgentAdapter for Codex, through `codex app-server`."""

from pathlib import Path

from claude_sessions.agents.adapter import CallLogger, LaunchSpec, QuestionAsker, ToolCallDecider
from claude_sessions.agents.capabilities import REQUIRED_CAPABILITIES
from claude_sessions.agents.codex.home import codex_home
from claude_sessions.agents.codex.seams import CodexDeps
from claude_sessions.agents.codex.session import CodexSession
from claude_sessions.agents.codex.status import CodexStatus, StatusReader
from claude_sessions.approvals import PermissionModeError, validate_permission_mode
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.roles import ROOM_ROLES

# Codex reads files only through its shell, which both refuse: it could read nothing.
ROOM_WORDS = (
    "Rooms can't run on Codex yet: it reads files only through the shell, which rooms don't allow."
)
PLAN_WORDS = (
    "Plan mode can't run on Codex: it reads files only through the shell, which plan mode refuses."
)


class CodexAdapter:
    """Runs agents on Codex. It costs none of Claude's plan usage."""

    name = "codex"
    capabilities = REQUIRED_CAPABILITIES
    spends_usage = False

    def __init__(self, state_dir: Path, deps: CodexDeps | None = None) -> None:
        self.home = codex_home(state_dir)
        self._deps = deps = deps or CodexDeps()
        self._status = StatusReader(self.home, deps)

    async def status(self, *, is_fresh: bool = False) -> CodexStatus:
        """Whether Codex is signed in and which models it lists."""
        return await self._status.read(is_fresh=is_fresh)

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> CodexSession:
        """Prepare a session (see AgentAdapter.open).

        Raises:
            SessionError: A room's agent.
            PermissionModeError: Plan mode, or a mode that is never allowed.
        """
        check_mode(spec.permission_mode)
        if spec.room is not None or spec.role in ROOM_ROLES:
            raise SessionError(ROOM_WORDS)
        if (spec.session_id is None) == (spec.resume is None):
            raise ValueError("Set exactly one of session_id and resume.")
        return CodexSession(self.home, spec, decide, ask, log_call, self._deps)


def check_mode(mode: str) -> str:
    """The mode, when Codex can run in it.

    Raises:
        PermissionModeError: It can't.
    """
    if validate_permission_mode(mode) == "plan":
        raise PermissionModeError(PLAN_WORDS)
    return mode
