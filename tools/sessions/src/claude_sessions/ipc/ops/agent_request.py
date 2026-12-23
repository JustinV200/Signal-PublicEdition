"""AgentRequest: what a caller asks for when it creates an agent (main or a manager).

Lives in ipc, not the daemon, because op handlers build it and ops never
import the daemon at runtime (see spec.py). The daemon's SessionManager takes
it as is. d05 fills in worktree and branch with dataclasses.replace before
handing it on, so the manager's create path never changes for worktrees.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from claude_sessions.approvals import DEFAULT_PERMISSION_MODE

if TYPE_CHECKING:
    from claude_sessions.daemon.room_mark import RoomMark


@dataclass(frozen=True)
class AgentRequest:
    """A new agent's launch details. Paths are as the caller gave them; the daemon checks them.

    Attributes:
        repo: The repo the agent works on (its name shows in the tree).
        prompt: The first user message.
        name: A short label for the tree, or None.
        cwd: Where the CLI runs, if not worktree or repo.
        worktree: The git worktree it works in, or None (then cwd defaults to it).
        branch: The branch it works on, or None.
        model: Model name or alias, or None for the settings' default.
        permission_mode: "default", "acceptEdits" or "plan".
        scratch: A scratch manager (throwaway worktree, never lands).
        room_mark: What the prompt's text marks it with, or None (daemon.room_text).
        owner_request: The owner_start request making it, or None.
        why: Why this model was chosen, in a sentence, or None.
    """

    repo: str
    prompt: str
    name: str | None = None
    cwd: str | None = None
    worktree: str | None = None
    branch: str | None = None
    model: str | None = None
    permission_mode: str = DEFAULT_PERMISSION_MODE
    scratch: bool = False
    room_mark: "RoomMark | None" = None
    owner_request: str | None = None
    why: str | None = None

    @classmethod
    def from_args(cls, args: dict[str, Any]) -> "AgentRequest":
        """Build one from an op's validated args; absent optional args keep their defaults.

        Args:
            args: Arguments that passed ipc.protocol validation, named like the fields.

        Returns:
            The request.
        """
        return cls(**args)
