"""write_atomic: replace a file's whole content at once (temp file, then os.replace).

Readers never see a half-written file, so reads need no lock.
"""

import os
import time
from pathlib import Path

REPLACE_ATTEMPTS = 25
REPLACE_RETRY_S = 0.02


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` atomically, creating its folder if needed.

    Raises:
        OSError: The file couldn't be written or replaced.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        temp.write_text(text, encoding="utf-8")
        for attempt in range(REPLACE_ATTEMPTS):
            try:
                os.replace(temp, path)
                return
            except PermissionError:
                # Windows won't replace a file a reader has open; it frees up in moments.
                if attempt == REPLACE_ATTEMPTS - 1:
                    raise
                time.sleep(REPLACE_RETRY_S)
    except OSError:
        temp.unlink(missing_ok=True)
        raise
