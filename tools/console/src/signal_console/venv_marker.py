"""The `signal-synced` marker of the console's venv: which uv.lock it was last synced to.

Same file and format setup writes (`<project>/.venv/signal-synced`, the sha256 of uv.lock as
hex; setup's sync/marker.py is the other copy, since tools stay standalone). Stdlib only,
because the restart helper imports it while `uv sync` replaces the console's packages.
"""

import hashlib
from pathlib import Path

MARKER_RELATIVE = Path(".venv") / "signal-synced"
LOCK_NAME = "uv.lock"


def _lock_hash(project: Path) -> str | None:
    try:
        return hashlib.sha256((project / LOCK_NAME).read_bytes()).hexdigest()
    except OSError:
        return None


def write_marker(project: Path) -> None:
    """Record that `project`'s venv matches its uv.lock (no-op without a lock or a venv)."""
    digest = _lock_hash(project)
    marker = project / MARKER_RELATIVE
    if digest is not None and marker.parent.is_dir():
        marker.write_text(digest, encoding="utf-8")


def is_behind(project: Path) -> bool:
    """True when the marker exists and differs from uv.lock (a missing marker is False)."""
    try:
        marker = (project / MARKER_RELATIVE).read_text(encoding="utf-8").strip()
    except OSError:
        return False
    digest = _lock_hash(project)
    return digest is not None and marker != digest
