"""The commit Signal was last fully synced and built at, in `.setup/update.json` (not in git).

It's written only when every step of an update finished, so a run after a failed one sees what
is still undone. No file means no update has started here, so the usual checks decide. A file
with no usable commit means an update started and may not have finished: do everything.
"""

import json
import os
import re
from pathlib import Path

RECORD_FILE = Path(".setup") / "update.json"
_COMMIT = re.compile(r"[0-9a-f]{40,64}")
UNKNOWN = ""


def read_synced(root: Path) -> str | None:
    """The commit last fully done, UNKNOWN when the file is there but unusable, None without one."""
    try:
        text = (root / RECORD_FILE).read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError:
        return UNKNOWN
    try:
        commit = json.loads(text)["synced"]
    except (ValueError, KeyError, TypeError):
        return UNKNOWN
    return commit if isinstance(commit, str) and _COMMIT.fullmatch(commit) else UNKNOWN


def write_synced(root: Path, commit: str) -> None:
    """Save `commit` (or UNKNOWN), atomically."""
    write_json(root / RECORD_FILE, {"synced": commit})


def write_json(path: Path, content: object) -> None:
    """Save `content` as JSON, atomically, making the folder when it isn't there."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(content), encoding="utf-8")
    os.replace(temp, path)
