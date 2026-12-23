"""The words and shapes of a room skill: names, caps, files, the snapshot hash and refusals.

Part of skills/. A skill is `skills/<name>/` in the room folder. Its digest is exactly the
console's `Snapshot.digest` (copied: tools stay standalone), so an import reviewed there and the
synced skill have the same hash.
"""

import hashlib
import re
from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

SKILLS_DIR = "skills"
SKILL_FILE = "SKILL.md"
# Narrower than the room settings' rule, so both accept every name we pin.
NAME_PATTERN = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
MAX_FILES = 300
MAX_TOTAL_BYTES = 5 << 20


class SkillRefused(ValueError):  # noqa: N818 (names the outcome)
    """A skill can't be reviewed, approved, imported or run; str() says why.

    `code` is one of: no_skill, bad_name, too_big, no_skill_file, dot_name, conflict,
    not_synced, not_approved, changed, damaged, mode, not_ready, taken, import.
    """

    def __init__(self, code: str, words: str) -> None:
        super().__init__(words)
        self.code = code


def dot_name(paths: Iterable[str]) -> str | None:
    """The first of `paths` (relative, with "/") holding a name that starts with ".", else None.

    A skill folder with `.claude-plugin/plugin.json` is loaded by Claude Code as a plugin, hooks
    and all, so a member who copies a skill out of the room would be exposed. No skill needs a
    hidden file or folder, so all are refused.
    """
    return next((p for p in paths if any(part.startswith(".") for part in p.split("/"))), None)


def digest_of(pairs: Iterable[tuple[str, str]]) -> str:
    """The skill hash of (path inside the skill, sha256 hex) pairs, in any order."""
    joined = "".join(f"{path}\0{sha}\n" for path, sha in sorted(pairs))
    return hashlib.sha256(joined.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class SkillFile:
    """One file held in memory: its path inside the skill (with "/") and its bytes."""

    path: str
    data: bytes

    @cached_property
    def sha256(self) -> str:
        """The hex SHA-256 of the bytes."""
        return hashlib.sha256(self.data).hexdigest()

    @cached_property
    def text(self) -> str | None:
        """The UTF-8 text, or None for a binary file (a NUL byte, or not UTF-8)."""
        if b"\0" in self.data:
            return None
        try:
            return self.data.decode("utf-8")
        except UnicodeDecodeError:
            return None


@dataclass(frozen=True)
class SkillSnapshot:
    """A whole skill in memory, its files sorted by path."""

    files: tuple[SkillFile, ...]

    @cached_property
    def digest(self) -> str:
        """The hash over every file's path and content."""
        return digest_of((file.path, file.sha256) for file in self.files)
