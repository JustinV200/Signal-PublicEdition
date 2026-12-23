"""The `signal-synced` marker: which uv.lock a project's venv was last synced to.

`setup sync` and setup's install steps write the sha256 of `uv.lock` to
`<project>/.venv/signal-synced`. MCP servers start with `--no-sync`, so a landed uv.lock
change leaves the venv behind; a marker that differs from the lock says so. A missing
marker (a venv made before M2 or by hand) gives no hint. packages/mcpshim keeps its own copy
of the hashing (tools stay standalone), so the two must agree: sha256 of the file, as hex.
"""

import hashlib
from pathlib import Path

MARKER_RELATIVE = Path(".venv") / "signal-synced"
LOCK_NAME = "uv.lock"


def lock_hash(project: Path) -> str | None:
    """The hash of `project`'s uv.lock; None when there's no lock."""
    try:
        return hashlib.sha256((project / LOCK_NAME).read_bytes()).hexdigest()
    except OSError:
        return None


def write_marker(project: Path) -> None:
    """Record that `project`'s venv now matches its uv.lock (no-op without a lock or a venv)."""
    digest = lock_hash(project)
    if digest is not None and (project / MARKER_RELATIVE).parent.is_dir():
        (project / MARKER_RELATIVE).write_text(digest, encoding="utf-8")


def is_behind(project: Path) -> bool:
    """True when the marker exists and differs from uv.lock (a missing marker is False)."""
    digest = lock_hash(project)
    try:
        marker = (project / MARKER_RELATIVE).read_text(encoding="utf-8").strip()
    except OSError:
        return False
    return digest is not None and marker != digest


def behind_hint(root: Path, name: str) -> str | None:
    """The status hint for tool `name` (folder tools/<name>), or None when it isn't behind."""
    if not is_behind(root / "tools" / name):
        return None
    return f"venv behind uv.lock: run `setup sync {name}`"
