"""secret_paths: whether a path is one of the owner's secret files.

The same lists the Claude adapter turns into deny rules (claude/secret_rules.py), for
agents whose file tools Signal gates itself (tool_gate.py).
"""

import fnmatch
import os
import re
from collections.abc import Iterator
from pathlib import Path

from claude_sessions.agents.claude.secret_rules import (
    ABSOLUTE_SECRET_PATHS,
    SECRET_COMMAND_WORDS,
    SECRET_DIRS,
    SECRET_HOME_PATHS,
    SECRET_NAME_PATTERNS,
    SECRET_PROJECT_DIRS,
)

# Folder names that are also everyday attributes: they count only with no letter or digit
# before the dot, so "self.state" is code. ".env" counts anywhere, as in "prod.env".
_ALONE_ONLY = frozenset({".state", ".cache", ".profile"})


# Committed in many repos to show which settings there are.
SAMPLE_NAME = ".env.example"


def _spelling(word: str) -> str:
    before = "(?<![A-Za-z0-9])" if word in _ALONE_ONLY else ""
    return before + re.escape(word)


# A word only counts when no letter or digit follows: ".env" isn't in "os.environ".
_COMMAND_WORD = re.compile(
    "(?:" + "|".join(map(_spelling, SECRET_COMMAND_WORDS)) + ")(?![A-Za-z0-9_])", re.IGNORECASE
)


# claude/secret_rules.py's PRIVATE_PATH_PATTERNS for the gate: a private job's worktree, as a
# path holds it and as a command or a glob would spell it.
_PRIVATE_PART = re.compile(r"private-s-.{8}", re.IGNORECASE)
_PRIVATE_SPELLED = re.compile(r"private-s-(?:[0-9a-f]{8}|[*?\[{])", re.IGNORECASE)


def is_private_path(path: Path) -> bool:
    """Whether path, as named or where its links lead, is in a private job's worktree.

    Kept apart from is_secret_path, which a private agent's own reads must pass.

    Args:
        path: An absolute path; it needn't exist.

    Returns:
        True for one inside, and for a path that can't be resolved.
    """
    try:
        return _in_private(Path(os.path.normpath(path))) or _in_private(path.resolve())
    except (OSError, RuntimeError, ValueError):
        return True


def is_private_spelled(text: str) -> bool:
    """Whether a command or pattern spells a private job's worktree."""
    return _PRIVATE_SPELLED.search(text) is not None


def _in_private(path: Path) -> bool:
    parts = [part.casefold() for part in path.parts]
    return any(
        part == ".signal-worktrees" and i + 2 < len(parts) and _PRIVATE_PART.fullmatch(parts[i + 2])
        for i, part in enumerate(parts)
    )


def is_secret_path(path: Path) -> bool:
    """Whether path, as named or where its links lead, is covered by the secret lists.

    Args:
        path: An absolute path; it needn't exist.

    Returns:
        True for a secret, and for a path that can't be resolved.
    """
    try:
        named = Path(os.path.normpath(path))
        return _is_listed(named) or _is_listed(path.resolve())
    except (OSError, RuntimeError, ValueError):  # A link loop, a NUL.
        return True


def holds_secret(folder: Path, max_entries: int) -> bool:
    """Whether a search of everything in folder could come across a secret or a private job.

    Goes by name, like the lists. Links in it aren't followed, as searches don't. `.git` is
    left out, and so is the sample file, which holds no secrets.

    Args:
        folder: The folder, resolved.
        max_entries: Past this many files and folders the answer is True.

    Returns:
        True also when part of the folder can't be listed.
    """
    if is_secret_path(folder):
        return True
    count = 0
    try:
        if any(p.is_relative_to(folder) and p.exists() for p in _secret_roots()):
            return True
        for root, folders, files in os.walk(folder, onerror=_raise):
            folders[:] = [name for name in folders if name != ".git"]
            count += len(folders) + len(files)
            if count > max_entries or any(map(_is_secret_name, (*folders, *files))):
                return True
            # A private job may search its own folder; nobody else's search may meet one.
            if _in_private(Path(root)) and not _in_private(folder):
                return True
            # The whole path, as the agent's folder may be in the middle of such a name.
            parts = [part.casefold() for part in Path(root).parts]
            if any(_has_run(parts, name.casefold().split("/")) for name in SECRET_PROJECT_DIRS):
                return True
    except (OSError, RuntimeError):
        return True
    return False


def _raise(error: OSError) -> None:
    raise error


def _is_secret_name(name: str) -> bool:
    """Whether a file or folder of this name is secret, or holds private jobs' worktrees."""
    folded = name.casefold()
    if folded == SAMPLE_NAME:
        return False
    if folded in SECRET_DIRS or folded == ".signal-worktrees":
        return True
    return any(fnmatch.fnmatchcase(folded, pattern) for pattern in SECRET_NAME_PATTERNS)


def secret_word(text: str) -> str | None:
    """The secret file's name a command or pattern spells, or None."""
    found = _COMMAND_WORD.search(text)
    return None if found is None else found.group()


def _is_listed(path: Path) -> bool:
    # Any case: a secret's name in another case is nothing an agent should be reading.
    parts = [part.casefold() for part in path.parts]
    if any(part in SECRET_DIRS for part in parts):
        return True
    if any(fnmatch.fnmatchcase(part, p) for part in parts for p in SECRET_NAME_PATTERNS):
        return True
    if any(_has_run(parts, folder.casefold().split("/")) for folder in SECRET_PROJECT_DIRS):
        return True
    folded = Path(str(path).casefold())
    return any(folded.is_relative_to(str(root).casefold()) for root in _secret_roots())


def _secret_roots() -> Iterator[Path]:
    """The secret files and folders with a fixed place, each as named and where it leads."""
    home = Path.home()
    roots = [home / entry for entry in SECRET_HOME_PATHS]
    # "//x/y" is the rule spelling of the absolute path "/x/y".
    roots += [Path(entry[1:]) for entry in ABSOLUTE_SECRET_PATHS]
    for root in roots:
        yield root
        yield root.resolve()


def _has_run(parts: list[str], wanted: list[str]) -> bool:
    """Whether wanted appears in parts as consecutive items."""
    return any(parts[i : i + len(wanted)] == wanted for i in range(len(parts)))
