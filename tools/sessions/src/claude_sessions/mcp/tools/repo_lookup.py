"""RepoLookup: finds the owner's repos by path or name for the tools that take a `repo`.

The repo scan runs in a worker thread (it reads the disk) and is reused for a
minute, so list_repos followed by start_session or create_manager walks the
disk once.
"""

import asyncio
import time
from pathlib import Path

from claude_sessions.config import Settings
from claude_sessions.mcp.tools.common import guarded
from claude_sessions.repos import Repo, find_repos, looks_like_path, resolve_repo

# shortcut: a repo created within this window isn't found by name until it passes.
REPO_CACHE_TTL_S = 60.0


class RepoLookup:
    """The repos under the configured roots, with a short-lived cache."""

    def __init__(self, settings: Settings) -> None:
        """Args: settings: Repo roots and search depth."""
        self._settings = settings
        # (monotonic time of the scan, its repos); see repos().
        self._cache: tuple[float, list[Repo]] | None = None

    async def repos(self) -> list[Repo]:
        """The repos under the roots, rescanned once REPO_CACHE_TTL_S old.

        Raises:
            ToolError: The scan failed.
        """
        now = time.monotonic()
        if self._cache is None or now - self._cache[0] > REPO_CACHE_TTL_S:
            settings = self._settings
            repos = await guarded(
                asyncio.to_thread(find_repos, settings.repo_roots, settings.max_depth)
            )
            self._cache = (now, repos)
        return self._cache[1]

    async def locate(self, repo: str) -> Path:
        """Resolve a repo path or name; only a name needs the (cached) repo scan.

        Raises:
            ToolError: No repo, or more than one, matches; or the path is outside the roots.
        """
        repos = () if looks_like_path(repo.strip()) else await self.repos()
        roots = self._settings.repo_roots
        return await guarded(asyncio.to_thread(resolve_repo, repo, repos, roots))
