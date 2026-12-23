"""Where the board page's static files live, and a version stamp for them.

The kiosk page stays open for days and never reloads by itself, so it keeps running
whatever JS it loaded, even after the files change on disk or a crashed daemon's
page reconnects to a new one. Scene messages carry static_version() (board.js
reloads when it changes), so the projector always runs the current page code,
the night sky included.
"""

import hashlib
from pathlib import Path

STATIC_DIR: Path = Path(__file__).resolve().parents[1] / "static"


def static_version(directory: Path = STATIC_DIR) -> str:
    """A stamp of every file under `directory`: its path, size and modified time.

    Any file added, removed or edited gives a new stamp. Stats only, no reads: about
    8 ms for the board page's ~85 files, paid once per scene message.

    Args:
        directory: The folder to stamp; the board page's static folder by default.

    Returns:
        A short hex digest.

    Raises:
        OSError: A file can't be stat'ed.
    """
    digest = hashlib.sha1(usedforsecurity=False)
    for path in sorted(directory.rglob("*")):
        if path.is_file():
            stat = path.stat()
            entry = f"{path.relative_to(directory).as_posix()}:{stat.st_size}:{stat.st_mtime_ns}\n"
            digest.update(entry.encode())
    return digest.hexdigest()[:16]
