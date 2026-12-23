"""Keep what a sync step takes away: the bytes of a replaced or removed file, on this PC only.

Part of files/conflicts. An editor can still show the old text when a newer version arrives; if
it then saves, the newer text is gone from the room folder but is still here:
`<state>/rooms/<id>/replaced/<sha256[:16]>/<file name>`.
"""

import logging
import os
import shutil
import time
from pathlib import Path

log = logging.getLogger(__name__)
KEPT_DIR = "replaced"
MAX_AGE_S = 30 * 24 * 3600
MAX_TOTAL_BYTES = 2 << 30
# Pruning reads everything kept, under the room's file lock: too slow to do on every step. So it
# runs after an hour, or sooner once a burst has kept enough to matter for the caps.
PRUNE_EVERY_S = 3600.0
PRUNE_EVERY_BYTES = 256 << 20
_NAME_CHARS = 16  # of the sha256
# Per kept folder since the daemon started: (monotonic time of the last prune, bytes kept since).
_unpruned: dict[Path, tuple[float, int]] = {}


def keep_replaced(state_folder: Path, path: Path, sha256: str, now: float) -> None:
    """Keep the file at `path` (content `sha256`) before it is replaced or removed, and prune when
    it is due.

    A hard link, or a copy where the disk can't link; never a move, since a crash between a move
    and the replace would read as a delete. A failure is logged and doesn't stop the step.
    """
    folder = state_folder / KEPT_DIR / sha256[:_NAME_CHARS]
    kept = folder / path.name
    try:
        folder.mkdir(parents=True, exist_ok=True)
        _link_or_copy(path, kept)
        os.utime(folder, (now, now))
        _prune_if_due(folder, kept.stat().st_size, now)
    except OSError as error:
        log.warning("files: can't keep the replaced %s: %s", path.name, error)


def _link_or_copy(path: Path, kept: Path) -> None:
    """Write `kept` afresh even when it is there: a link made for a step that was then refused is
    still the live file, which may have been edited in place since. Built under another name, so
    a crash never leaves a short file as `kept`."""
    half = kept.with_name(".copying")
    half.unlink(missing_ok=True)
    try:
        os.link(path, half)
    except OSError:
        shutil.copy2(path, half)
    os.replace(half, kept)
    half.unlink(missing_ok=True)  # a rename between two links to one file does nothing on Linux


def _prune_if_due(newest: Path, added: int, now: float) -> None:
    """Count `added` bytes kept in `newest`; prune after an hour or PRUNE_EVERY_BYTES. The hour is
    monotonic, so a changed PC clock can't stop pruning."""
    root, clock = newest.parent, time.monotonic()
    pruned, unpruned = _unpruned.get(root, (float("-inf"), 0))
    unpruned += added
    if clock - pruned >= PRUNE_EVERY_S or unpruned >= PRUNE_EVERY_BYTES:
        pruned, unpruned = clock, 0
        _prune(root, newest, now)
    _unpruned[root] = pruned, unpruned


def _prune(root: Path, newest: Path, now: float) -> None:
    """Drop folders past MAX_AGE_S, then the oldest while the total is over MAX_TOTAL_BYTES.
    `newest`, just kept, stays."""
    kept = []
    for folder in root.iterdir():
        size = sum(file.stat().st_size for file in folder.iterdir())
        kept.append((folder.stat().st_mtime, size, folder))
    total = sum(size for _, size, _ in kept)
    for mtime, size, folder in sorted(kept):
        if folder != newest and (now - mtime > MAX_AGE_S or total > MAX_TOTAL_BYTES):
            try:
                shutil.rmtree(folder)
            except OSError as error:  # read-only or open: its size stays, so others make up for it
                log.warning("files: can't prune the kept %s: %s", folder.name, error)
                continue
            total -= size
