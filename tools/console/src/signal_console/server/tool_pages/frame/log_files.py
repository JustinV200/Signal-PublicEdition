"""Where each tool keeps its main log, for the Advanced drawer's `Log` fact (ds3 frame spec 3.3).

No setup command names a tool's log, so the frame keeps this table. A path is repo-relative and is
shown only when the file exists, so a wrong or not-yet-written path just hides the row. A tool
whose log lives outside the repo (the analysis chamber's, under its config's `log_dir`) names it in
its own Advanced slot instead.
"""

from pathlib import Path

LOG_FILES: dict[str, str] = {
    "sessions": "tools/sessions/.state/daemon.log",
    "usage": "tools/usage/.state/errors.log",
    "scheduler": "tools/scheduler/.state/daemon.log",
    "mail-digest": "tools/mail-digest/.state/mail-digest.log",
    "rcs": "tools/rcs/.state/daemon.log",
    "brief": "tools/brief/.state/hook.log",
    "whiteboard": "tools/whiteboard/.state/daemon.log",
    "sleepmode": "tools/sleepmode/.state/sleepmode.log",
    "trading-desk": "tools/trading-desk/.state/logs/daemon.log",
    "keyforge": "tools/keyforge/.state/app.log",
}


def log_file(tool: str, repo_root: Path) -> str | None:
    """`tool`'s log path (repo-relative, forward slashes) when the table names one and it exists.

    Args:
        tool: The tools.json id.
        repo_root: The repo root the path is relative to.

    Returns:
        The path, or None when the tool has no entry or the file isn't there.
    """
    path = LOG_FILES.get(tool)
    return path if path and (repo_root / path).is_file() else None
