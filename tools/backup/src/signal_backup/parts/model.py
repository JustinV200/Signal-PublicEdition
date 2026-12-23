"""The shapes `backup sources --json` shows."""

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Part:
    """One thing that gets backed up.

    Attributes:
        id: "signal", "claude", "git:<name>", "extra:<n>" and so on; restore selects by it.
        kind: "tree", "file" or "git".
        path: The folder, file or repo.
        exists: Whether it was there when the parts were listed.
        exclude: Fixed paths left out of it; `*` stands for one folder or name part. fleet
            leaves these behind too, so a rule that is only for the backup goes in lean/.
        secret: Whether it holds keys or tokens.
    """

    id: str
    kind: str
    path: Path
    exists: bool
    exclude: tuple[Path, ...] = ()
    secret: bool = False


@dataclass(frozen=True)
class Reenter:
    """Something a restore on another PC can't bring back: the user does it again."""

    tool: str
    what: str
