"""AgentTools: the behaviour behind main's agent-tree tools (spec 7.1, 7.2).

Main uses these to see the tree, create managers in worktrees, message,
stop, compact, clear and remove them, and adopt sessions open elsewhere.
Each is one daemon op; only create_manager resolves a repo name first.
Optional arguments the caller left empty are not sent, so the daemon's
defaults apply.
"""

from typing import Any, Literal

from claude_sessions.mcp.tools.common import (
    DaemonCall,
    PermissionMode,
    call_json,
    guarded,
    mark_owners_own,
    to_json,
)
from claude_sessions.mcp.tools.repo_lookup import RepoLookup

# What each create_manager kind sends the daemon: code gets a worktree, life works in life/.
_KIND_ARGS: dict[str, dict[str, Any]] = {
    "code": {"writes_code": True},
    "read": {"writes_code": False},
    "life": {"writes_code": False, "kind": "life"},
}


class AgentTools:
    """Backs the agent-tree tools. Tool parameters are named as the tools' schemas show them."""

    def __init__(self, lookup: RepoLookup, call_daemon: DaemonCall) -> None:
        """Configure the tools.

        Args:
            lookup: Finds repos by path or name (create_manager).
            call_daemon: Sends one request to the (running) daemon; tests pass a fake.
        """
        self._lookup = lookup
        self._call_daemon = call_daemon

    async def list_tree(self) -> str:
        """See descriptions.agent_tools.LIST_TREE."""
        tree = await guarded(self._call_daemon("tree", {}))
        if isinstance(tree, dict) and isinstance(tree.get("managers"), list):
            tree = {**tree, "managers": [mark_owners_own(node) for node in tree["managers"]]}
        return to_json(tree)

    async def create_manager(
        self,
        repo: str,
        prompt: str,
        name: str = "",
        model: str = "",
        permission_mode: PermissionMode = "default",
        kind: Literal["code", "life", "read"] = "code",
        force: bool = False,
        scratch: bool = False,
        size: Literal["small", "normal", "hard"] = "normal",
        prefer: Literal["", "local", "best"] = "",
        why: str = "",
    ) -> str:
        """See descriptions.agent_tools.CREATE_MANAGER."""
        repo_path = await self._lookup.locate(repo)
        args: dict[str, Any] = {
            "repo": str(repo_path),
            "prompt": prompt,
            "permission_mode": permission_mode,
            **_KIND_ARGS[kind],
            "force": force,
            "scratch": scratch,
            **_given(
                name=name,
                model=model,
                size="" if size == "normal" else size,
                prefer=prefer,
                why=why,
            ),
        }
        return await self._daemon("create_manager", args)

    # `id` shadows the builtin, but it is the argument name the tool schema promises.
    async def message_agent(self, id: str, prompt: str) -> str:
        """See descriptions.agent_tools.MESSAGE_AGENT."""
        return await self._daemon("send", {"id": id, "prompt": prompt})

    async def stop_and_send(self, id: str, prompt: str) -> str:
        """See descriptions.agent_tools.STOP_AND_SEND."""
        return await self._daemon("stop_and_send", {"id": id, "prompt": prompt})

    async def compact_agent(self, id: str) -> str:
        """See descriptions.agent_tools.COMPACT_AGENT."""
        return await self._daemon("compact", {"id": id})

    async def clear_agent(self, id: str) -> str:
        """See descriptions.agent_tools.CLEAR_AGENT."""
        return await self._daemon("clear", {"id": id})

    async def remove_manager(self, id: str) -> str:
        """See descriptions.agent_tools.REMOVE_MANAGER."""
        return await self._daemon("remove_agent", {"id": id})

    async def list_live_sessions(self) -> str:
        """See descriptions.agent_tools.LIST_LIVE_SESSIONS."""
        return await self._daemon("list_live", {})

    async def adopt_session(
        self, pid: int = 0, claude_session_id: str = "", prompt: str = ""
    ) -> str:
        """See descriptions.agent_tools.ADOPT_SESSION."""
        args = _given(claude_session_id=claude_session_id, prompt=prompt)
        if pid:
            args["pid"] = pid
        return await self._daemon("adopt", args)

    async def _daemon(self, op: str, args: dict[str, Any]) -> str:
        """Run one daemon op and return its result as JSON text."""
        return await call_json(self._call_daemon, op, args)


def _given(**texts: str) -> dict[str, str]:
    """The non-blank text arguments, stripped; blank ones fall back to the daemon's default."""
    return {key: value.strip() for key, value in texts.items() if value.strip()}
