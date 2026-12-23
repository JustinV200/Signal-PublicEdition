"""RemotePath: the few `pathlib.Path` methods the scenarios use, run on the other PC.

It deliberately has no `__fspath__`, so a remote path handed to local file code fails loudly
instead of touching a local file of the same name.
"""

from pathlib import PurePosixPath
from typing import Any


class RemotePath:
    """A path on the PC behind `pipe` (anything with `call(op, *args)`)."""

    def __init__(self, pipe: Any, text: str) -> None:
        self.pipe = pipe
        self._pure = PurePosixPath(text)

    def __str__(self) -> str:
        return str(self._pure)

    def __repr__(self) -> str:
        return f"RemotePath({str(self)!r})"

    def __truediv__(self, other: str) -> "RemotePath":
        return RemotePath(self.pipe, str(self._pure / other))

    def __eq__(self, other: object) -> bool:
        return isinstance(other, RemotePath) and self._pure == other._pure

    def __hash__(self) -> int:
        return hash(self._pure)

    @property
    def name(self) -> str:
        """The last part."""
        return self._pure.name

    @property
    def parent(self) -> "RemotePath":
        """The folder holding this path."""
        return RemotePath(self.pipe, str(self._pure.parent))

    def is_relative_to(self, other: "RemotePath") -> bool:
        """True when this path is `other` or below it."""
        return self._pure.is_relative_to(other._pure)

    def exists(self) -> bool:
        """True when something is at this path."""
        return self.pipe.call("exists", self)

    def is_file(self) -> bool:
        """True when this is a file."""
        return self.pipe.call("is_file", self)

    def read_bytes(self) -> bytes:
        """The file's content."""
        return self.pipe.call("read", self)

    def read_text(self, encoding: str = "utf-8", errors: str = "strict") -> str:
        """The file's content as text."""
        return self.read_bytes().decode(encoding, errors)

    def write_bytes(self, data: bytes) -> None:
        """Replace the file's content."""
        self.pipe.call("write", self, data)

    def write_text(self, text: str, encoding: str = "utf-8") -> None:
        """Replace the file's content with text."""
        self.write_bytes(text.encode(encoding))

    def mkdir(self, parents: bool = False, exist_ok: bool = False) -> None:
        """Make this folder."""
        self.pipe.call("mkdir", self, parents, exist_ok)

    def unlink(self) -> None:
        """Delete this file."""
        self.pipe.call("unlink", self)

    def replace(self, target: "RemotePath") -> None:
        """Atomically move this file over `target`."""
        self.pipe.call("replace", self, target)

    def glob(self, pattern: str) -> list["RemotePath"]:
        """The paths below that match."""
        return self.pipe.call("glob", self, pattern)

    def rglob(self, pattern: str) -> list["RemotePath"]:
        """`glob` at any depth."""
        return self.glob(f"**/{pattern}")
