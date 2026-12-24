"""SessionTools: the behaviour behind the original session tools (start, send, status, resume...).

Repo and transcript listings run here, in the MCP process (in a worker
thread, since they read the disk). Everything about managed sessions goes to
the daemon, which is started in the background on first use.
"""

import asyncio
from dataclasses import asdict
from typing import Any

from claude_sessions.mcp.tools.common import (
    DaemonCall,
    PermissionMode,
    call_json,
    guarded,
    mark_owners_own,
    to_json,
)
from claude_sessions.mcp.tools.repo_lookup import RepoLookup
from claude_sessions.repos import list_transcripts
from claude_sessions.text import format_local_time_ms

# The newest reply is usually all a caller needs; older ones cost up to 8000 chars each.
DEFAULT_LAST_N = 1
# list_managed_sessions shows this many of the newest sessions, plus any older live ones.
MAX_LISTED_SESSIONS = 10


class SessionTools:
    """Backs the session tools. Tool parameters are named as the tools' schemas show them."""

    def __init__(self, lookup: RepoLookup, call_daemon: DaemonCall) -> None:
        """Configure the tools.

        Args:
            lookup: Finds repos by path or name.
            call_daemon: Sends one request to the (running) daemon; tests pass a fake.
        """
        self._lookup = lookup
        self._call_daemon = call_daemon

    async def list_repos(self, query: str = "") -> str:
        """See descriptions.session_tools.LIST_REPOS."""
        repos = await self._lookup.repos()
        wanted = query.strip().lower()
        matching = [r for r in repos if wanted in r.name.lower() or wanted in str(r.path).lower()]
        return to_json(
            [{"name": r.name, "path": str(r.path), "is_git": r.is_git} for r in matching]
        )

    async def list_sessions(self, repo: str = "") -> str:
        """See descriptions.session_tools.LIST_SESSIONS."""
        repo_path = await self._lookup.locate(repo) if repo.strip() else None
        transcripts = await guarded(asyncio.to_thread(list_transcripts, repo_path))
        rows = []
        for transcript in transcripts:
            row = asdict(transcript)
            row["last_modified"] = format_local_time_ms(row.pop("last_modified_ms"))
            if repo_path is not None:
                del row["cwd"]  # Every row has the repo the caller asked for.
            rows.append(row)
        return to_json(rows)

    async def start_session(
        self, repo: str, prompt: str, model: str = "", permission_mode: PermissionMode = "default"
    ) -> str:
        """See descriptions.session_tools.START_SESSION."""
        repo_path = await self._lookup.locate(repo)
        args: dict[str, Any] = {
            "repo": str(repo_path),
            "prompt": prompt,
            "permission_mode": permission_mode,
        }
        if model.strip():
            args["model"] = model.strip()
        return await self._daemon("start", args)

    # `id` shadows the builtin, but it is the argument name the tool schema promises.
    async def send_to_session(self, id: str, prompt: str) -> str:
        """See descriptions.session_tools.SEND_TO_SESSION."""
        return await self._daemon("send", {"id": id, "prompt": prompt})

    async def session_status(
        self, id: str, last_n: int = DEFAULT_LAST_N, read_room_text: bool = False
    ) -> str:
        """See descriptions.session_tools.SESSION_STATUS."""
        args: dict[str, Any] = {"id": id, "last_n": last_n}
        if read_room_text:
            args["read_room_text"] = True
        status = await guarded(self._call_daemon("status", args))
        return to_json(mark_owners_own(status))

    async def resume_session(self, claude_session_id: str, prompt: str) -> str:
        """See descriptions.session_tools.RESUME_SESSION."""
        return await self._daemon("resume", {"session": claude_session_id, "prompt": prompt})

    async def stop_session(self, id: str) -> str:
        """See descriptions.session_tools.STOP_SESSION."""
        return await self._daemon("stop", {"id": id})

    async def list_managed_sessions(self) -> str:
        """See descriptions.session_tools.LIST_MANAGED_SESSIONS."""
        sessions = await guarded(self._call_daemon("list", {}))
        # The daemon lists newest first; old stopped sessions are rarely wanted.
        shown = [s for i, s in enumerate(sessions) if s["is_live"] or i < MAX_LISTED_SESSIONS]
        return to_json([mark_owners_own(session) for session in shown])

    async def _daemon(self, op: str, args: dict[str, Any]) -> str:
        """Run one daemon op and return its result as JSON text."""
        return await call_json(self._call_daemon, op, args)
