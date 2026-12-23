"""The trading desk's Advanced file facts: four files under `.state`, read by metadata only.

Pure file reads (no CLI calls), split from `provider.py`, which calls `state_files` in `advanced`.
"""

from typing import Any

from signal_console.server.tool_pages.desk._shared import iso_mtime, repo_path
from signal_console.server.tool_pages.frame import ProviderContext

STATE_FOLDER = ("tools", "trading-desk", ".state")
BACKUP_PATTERN = "desk-*.db"
FILES = (
    ("Database", ("desk.db",)),
    ("Backups", ("backups",)),
    ("Plans", ("plans",)),
    ("Daemon log", ("logs", "daemon.log")),
)


def state_files(ctx: ProviderContext) -> list[dict[str, Any]]:
    """The four .state files: where, whether they exist and when they last changed.

    Args:
        ctx: the provider context (its `repo_root` locates the state folder).

    Returns:
        One `{label, path, exists, modified}` fact per file; reads file metadata only.
    """
    state = ctx.repo_root.joinpath(*STATE_FOLDER)
    facts = []
    for label, parts in FILES:
        path = state.joinpath(*parts)
        modified = iso_mtime(path)
        if label == "Backups":
            newest = max(path.glob(BACKUP_PATTERN), default=None, key=lambda p: p.name)
            modified = iso_mtime(newest) if newest else None
        facts.append(
            {
                "label": label,
                "path": repo_path(ctx.repo_root, path),
                "exists": path.exists(),
                "modified": modified,
            }
        )
    return facts
