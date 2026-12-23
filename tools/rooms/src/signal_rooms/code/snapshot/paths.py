"""Which changed paths must not leave the machine: they get reset to the base version."""

import logging
from pathlib import Path

from signal_rooms.code.git import run_git
from signal_rooms.code.repos import LinkedRepo, is_shared
from signal_rooms.code.snapshot.errors import SnapshotError
from signal_rooms.files import path_key

_log = logging.getLogger(__name__)
SYMLINK_MODE = "120000"
_REPLACEMENT = "\ufffd"  # run_git decodes with errors="replace": a bad name can't be matched


def changed_paths(root: Path, base: str, env: dict[str, str]) -> list[tuple[str, str]]:
    """(path, new mode) for every path in the temp index that differs from `base`."""
    raw = run_git(root, ["diff-index", "--cached", "--raw", "-z", "--no-renames", base], env=env)
    fields = raw.split("\0")
    records = []
    # Records alternate ":<modes/ids> <status>" and "<path>"; the list ends with an empty field.
    for meta, path in zip(fields[0::2], fields[1::2], strict=False):
        records.append((path, meta.split()[1]))
    return records


def _escapes_toplevel(top: Path, path: str) -> bool:
    """True when the file's real location is outside the repo (junction, reparse point)."""
    return not (top / path).resolve().is_relative_to(top.resolve())


def _is_hardlinked(top: Path, path: str) -> bool:
    """True when the file has other names: its content may also live outside the repo."""
    try:
        return (top / path).stat().st_nlink > 1
    except OSError:
        return False  # deleted or unreadable: nothing would leave


def hidden_paths(top: Path, env: dict[str, str]) -> frozenset[str]:
    """Keys (`path_key`) of paths whose local state the member keeps, though git tracks them.

    Those flagged --assume-unchanged or --skip-worktree in the member's own index, and those an
    ignore rule matches that are in the temp index (read from HEAD) but no longer in the
    member's, as after `git rm --cached`. An ignored file the member's index does track (added
    with -f, or committed before the rule) is ordinary work and isn't hidden. A temp index has
    none of the flags and `add -A` would stage all of these.

    Keys, because after a case-only rename the member's index and HEAD spell one file two ways.
    """
    # No env: this one reads the member's own index. A lowercase tag is assume-unchanged, S is
    # skip-worktree.
    tagged = [line for line in run_git(top, ["ls-files", "-v", "-z"]).split("\0") if line]
    flagged = {line[2:] for line in tagged if line[0].islower() or line[0] == "S"}
    args = ["ls-files", "-c", "-i", "--exclude-standard", "-z"]
    ignored = set(run_git(top, args, env=env).split("\0"))
    removed = ignored - {line[2:] for line in tagged}
    return frozenset(path_key(path) for path in flagged.union(removed) if path)


def unshared_paths(
    repo: LinkedRepo, top: Path, branch: str, base: str, env: dict[str, str]
) -> list[str]:
    """The changed paths that must be reset to their base version.

    A path is unshared when the sharing rules say so, it is a symlink (its target text would
    leave), or its real location isn't inside the repo.

    Raises:
        SnapshotError: A changed path isn't valid UTF-8 or has control characters (fail closed).
    """
    unshared = []
    for path, mode in changed_paths(top, base, env):
        # run_git's text decoding can't return these names to git exactly (CR becomes LF).
        if _REPLACEMENT in path or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
            raise SnapshotError(
                "a changed file has a name with odd characters (not UTF-8 or control codes); "
                "rename or ignore it"
            )
        if mode == SYMLINK_MODE:
            _log.info("snapshot: symlink %s left out", path)
            unshared.append(path)
        elif _is_hardlinked(top, path):
            _log.info("snapshot: hardlinked file %s left out", path)
            unshared.append(path)
        elif not is_shared(repo, branch, path) or _escapes_toplevel(top, path):
            unshared.append(path)
    return unshared
