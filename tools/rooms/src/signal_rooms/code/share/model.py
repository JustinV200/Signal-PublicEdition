"""The plain data and limits of agent file sharing.

Part of code/share. A `Source` is a file judged fit to leave; a `Share` is a frozen copy of one,
waiting to be placed in the room.
"""

from dataclasses import dataclass
from pathlib import Path

MAX_SHARE_BYTES = 100 << 20
MAX_PENDING = 20
KEEP_S = 7 * 86400


class ShareError(ValueError):
    """A share is refused; str() says why, for the person."""


@dataclass(frozen=True)
class Source:
    """A file in a linked repo or one of its worktrees. `rel` is relative to `top`, with '/'."""

    repo_id: str
    top: Path
    rel: str
    real: Path
    branch: str


@dataclass(frozen=True)
class Share:
    """A frozen copy. `name` is its file name in the room, `source` its repo-relative path and
    `sha256` the hash taken while freezing."""

    id: str
    name: str
    source: str
    repo: str
    branch: str
    agent: str
    size: int
    sha256: str
    asked_at: int
