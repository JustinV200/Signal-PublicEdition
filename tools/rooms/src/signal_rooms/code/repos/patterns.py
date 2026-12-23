"""Sharing patterns: the built-in excludes, validation of member input and path matching.

Every check fails closed: a path that can't be put in one plain form is never shared. Windows
ignores case and trailing dots/spaces and has alternate streams, so paths and patterns are
compared casefolded with those removed.
"""

import fnmatch
import re
import unicodedata
from collections.abc import Iterable

from signal_rooms.checks import has_control_chars
from signal_rooms.code.repos.errors import RepoError

# Always apply and can't be removed: no pattern may start with "!" (negation), so none undoes them.
BUILTIN_EXCLUDES = (".env*", "*.pem", "*.key", "id_*", "secrets/")
MAX_PATTERNS = 256
MAX_PATTERN_CHARS = 200
_BRANCH = re.compile(r"[A-Za-z0-9._/*-]{1,200}")
_WILDCARDS = set("*?[")
_SHORT_NAME = re.compile(r"~\d")


def _clean(text: object, what: str) -> tuple[str, list[str]]:
    """The NFC text and its segments, or RepoError when `text` breaks a shared pattern rule."""
    if not isinstance(text, str):
        raise RepoError(f"a {what} must be text")
    text = unicodedata.normalize("NFC", text)
    if not 1 <= len(text) <= MAX_PATTERN_CHARS:
        raise RepoError(f"a {what} must be 1 to {MAX_PATTERN_CHARS} characters")
    if has_control_chars(text) or "\\" in text or "::" in text:
        raise RepoError(f"a {what} can't have control characters, backslashes or '::'")
    if text.startswith(("!", "/")):
        raise RepoError(f"a {what} can't start with '!' or '/' ({text!r})")
    segments = text.rstrip("/").split("/")
    if any(part in ("", ".", "..") for part in segments):
        raise RepoError(f"a {what} can't have empty, '.' or '..' parts ({text!r})")
    return text, segments


def validate_pattern(text: object) -> str:
    """The pattern in NFC, or RepoError. No negation, so built-in excludes can't be undone."""
    return _clean(text, "pattern")[0]


def validate_folder(text: object) -> str:
    """A folder to share (no wildcards), NFC, without a trailing '/'.

    Raises:
        RepoError: It breaks the pattern rules or has wildcards.
    """
    folder = _clean(text, "folder")[0].rstrip("/")
    if _WILDCARDS & set(folder):
        raise RepoError(f"a folder can't have wildcards ({folder!r})")
    return folder


def validate_branch(text: object) -> str:
    """A branch name or pattern (letters, digits, `._/*-`).

    Raises:
        RepoError: Wrong characters, too long or '..'.
    """
    if not isinstance(text, str) or not _BRANCH.fullmatch(text) or ".." in text:
        raise RepoError(f"not a branch name or pattern: {text!r}")
    return text


def _fold(segment: str) -> str:
    """NFC, trailing dots and spaces stripped (Windows ignores them), casefolded."""
    return unicodedata.normalize("NFC", segment).rstrip(". ").casefold()


def path_segments(path: str) -> tuple[str, ...] | None:
    """The matching form of a repo-relative path, or None (never shared).

    None for: empty, absolute, backslashes, empty/'.'/'..' parts, a ':' (NTFS streams) or
    control characters, an 8.3 short name (`~1`) or a `.git` part.
    """
    if not path or has_control_chars(path) or "\\" in path or ":" in path:
        return None
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        return None
    folded = tuple(_fold(part) for part in parts)
    # "" = only dots/spaces; ~N = an 8.3 short name (ENV~1 opens .env); .git = repo internals.
    if "" in folded or ".git" in folded or any(_SHORT_NAME.search(part) for part in parts):
        return None
    return folded


def is_excluded(segments: tuple[str, ...], patterns: Iterable[str]) -> bool:
    """True when any pattern matches the path (`segments` come from `path_segments`).

    A pattern without an inner '/' matches any one segment; one with an inner '/' is anchored
    at the repo root and matches the path or any parent folder of it.
    """
    for pattern in patterns:
        parts = unicodedata.normalize("NFC", pattern).rstrip("/").casefold().split("/")
        if len(parts) == 1:
            if any(fnmatch.fnmatchcase(segment, parts[0]) for segment in segments):
                return True
        elif len(segments) >= len(parts) and all(
            fnmatch.fnmatchcase(segment, part)
            for segment, part in zip(segments, parts, strict=False)
        ):
            return True
    return False
