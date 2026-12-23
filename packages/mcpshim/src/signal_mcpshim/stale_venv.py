"""Tells when an MCP server's venv is behind its uv.lock, so a failed start can say so.

The shim launches servers with `--no-sync`, so a landed uv.lock change leaves the venv behind
and the server dies with ModuleNotFoundError. `setup sync` (tools/setup) writes the hash of
uv.lock to `<project>/.venv/signal-synced`; this module compares it. A missing marker (a venv
made before the marker existed, or by hand) gives no hint. Setup keeps its own copy of the
hashing (tools stay standalone), so the two must agree: sha256 of the lock file, as hex.
"""

import hashlib
from pathlib import Path

MARKER_RELATIVE = Path(".venv") / "signal-synced"
LOCK_NAME = "uv.lock"
PROJECT_FLAG = "--project"


def project_of(command: list[str]) -> str | None:
    """The folder after `--project` in a server command (`uv run --project tools/mail ...`)."""
    for index, word in enumerate(command[:-1]):
        if word == PROJECT_FLAG:
            return command[index + 1]
    return None


def stale_venv_hint(command: list[str], cwd: Path | None = None) -> str | None:
    """The hint to show when the command's project venv differs from its uv.lock, else None.

    Args:
        command: the server's command line; its `--project` names the venv's project,
            relative to `cwd`.
        cwd: where relative project paths start (default: the current folder).

    Returns:
        A sentence naming `setup sync <name>`, or None when the marker matches, the marker
        or the lock is missing, or the command has no `--project`.
    """
    project = project_of(command)
    if project is None:
        return None
    folder = (cwd or Path.cwd()) / project
    try:
        marker = (folder / MARKER_RELATIVE).read_text(encoding="utf-8").strip()
        current = hashlib.sha256((folder / LOCK_NAME).read_bytes()).hexdigest()
    except OSError:
        return None
    if marker == current:
        return None
    return f"venv behind uv.lock: run `setup sync {folder.name}`"
