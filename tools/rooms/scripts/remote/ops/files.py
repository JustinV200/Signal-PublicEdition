"""Agent ops on files: only below the agent's own temp root."""

import os
from pathlib import Path


class Root:
    """The one folder the agent may touch."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder.resolve()

    def inside(self, path: Path) -> Path:
        """`path`, checked to be the root or below it after links and `..` are resolved.

        Raises:
            PermissionError: it isn't.
        """
        resolved = Path(path).resolve()
        if not resolved.is_relative_to(self.folder):
            raise PermissionError(f"{path} is outside the agent's folder")
        return Path(path)

    def ops(self) -> dict:
        """The file ops by name; each checks every path it is given."""
        return {
            "exists": lambda p: self.inside(p).exists(),
            "is_file": lambda p: self.inside(p).is_file(),
            "read": lambda p: self.inside(p).read_bytes(),
            "write": self._write,
            "mkdir": lambda p, parents, ok: self.inside(p).mkdir(parents=parents, exist_ok=ok),
            "unlink": lambda p: self.inside(p).unlink(),
            "replace": lambda p, to: os.replace(self.inside(p), self.inside(to)),
            "glob": self._glob,
        }

    def _write(self, path: Path, data: bytes) -> None:
        self.inside(path).write_bytes(data)

    def _glob(self, path: Path, pattern: str) -> list[Path]:
        if ".." in pattern:
            raise PermissionError("a pattern can't go up")
        return [self.inside(found) for found in self.inside(path).glob(pattern)]
