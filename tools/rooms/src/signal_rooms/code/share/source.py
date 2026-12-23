"""May this file leave the machine? Path, worktree, sharing-rule and git checks.

Part of code/share. Every doubt refuses: an odd path, a link, a git error or unreadable rules.
"""

import logging
import os
import re
import stat
from dataclasses import replace
from pathlib import Path

from signal_rooms.choices import agreed
from signal_rooms.code.git import GitError, run_git
from signal_rooms.code.repos import (
    LinkedRepo,
    RepoError,
    RepoRules,
    is_shared,
    links_in_force,
)
from signal_rooms.code.share.model import ShareError, Source
from signal_rooms.daemon.context import DaemonContext
from signal_rooms.files import FilePathError, check_rel_path, is_link_or_reparse

log = logging.getLogger(__name__)

# `.git` steers git, `.state` and `.cache` hold tools' secrets and tokens.
_NEVER_PARTS = frozenset({".git", ".state", ".cache"})
MAX_POINTER_BYTES = 4096
NOT_ALLOWED_PATH = "That path can't be shared."
NOT_LINKED = "That file isn't in a repo linked to this room."
RULES_KEEP = "Your sharing rules keep that file on this PC."
GIT_FAILED = "Couldn't check this file against git."
GIT_KEEPS = "Git ignores, flags or filters that file, so it isn't shared."


def load_repos(context: DaemonContext, room: str) -> list[LinkedRepo]:
    """The room's linked repos as they count now (read fresh).

    Raises:
        ShareError: the rules can't be read.
    """
    try:
        with agreed(context.components.get("sync"), room) as agreement:
            return links_in_force(context.state_dir, room, agreement)
    except RepoError as error:
        log.warning("share: %s", error)
        raise ShareError("Couldn't read your sharing rules.") from error


def check_rules(repos: list[LinkedRepo], repo_id: str, branch: str, rel: str) -> None:
    """Refuse unless the repo is still linked and its rules share `rel` on `branch`.

    Raises:
        ShareError: they don't.
    """
    repo = next((r for r in repos if r.id == repo_id), None)
    if repo is None or not is_shared(repo, branch, rel):
        raise ShareError(RULES_KEEP)


def locate(raw: str, repos: list[LinkedRepo], state_dir: Path) -> Source:
    """Find the plain file `raw` names inside a linked clone or a worktree of one.

    Raises:
        ShareError: the path, the repo or a link on the way isn't acceptable.
    """
    try:
        real = _resolve(raw, state_dir)
        top = next((p for p in real.parents if os.path.lexists(p / ".git")), None)
        if top is None:
            raise ShareError(NOT_LINKED)
        repo = next((r for r in repos if _same(os.path.realpath(r.path), top)), None)
        repo = repo or worktree_of(top, repos)
        if repo is None:
            raise ShareError(NOT_LINKED)
        _refuse_links(Path(raw), top)
        rel = real.relative_to(top).as_posix()
        check_rel_path(f"repo/{rel}")
        _check_in_clone(repo, top, real)
        branch = run_git(top, ["symbolic-ref", "--short", "-q", "HEAD"], ok_codes=(0, 1))
    except (OSError, FilePathError) as error:
        raise ShareError(NOT_ALLOWED_PATH) from error
    except GitError as error:
        log.warning("share: %s", error)
        raise ShareError(GIT_FAILED) from error
    return Source(repo.id, top, rel, real, branch)


def _same(first: str | Path, second: str | Path) -> bool:
    return os.path.normcase(first) == os.path.normcase(second)


def _is_remote(path: str) -> bool:
    """True for a UNC or device path (two leading slashes of either kind)."""
    return path[:2].replace("\\", "/") == "//"


def _resolve(raw: str, state_dir: Path) -> Path:
    """The real path of `raw`, after refusing shapes that name something else than they say."""
    if (
        _is_remote(raw)
        or "\0" in raw
        or not Path(raw).is_absolute()
        or ":" in os.path.splitdrive(raw)[1]  # an alternate data stream
        or ".." in re.split(r"[\\/]", raw)
    ):
        raise ShareError(NOT_ALLOWED_PATH)
    real = os.path.realpath(raw, strict=True)
    path = Path(real)
    if (
        _is_remote(real)
        or _NEVER_PARTS & {part.casefold() for part in path.parts}
        or path.is_relative_to(os.path.realpath(state_dir))
    ):
        raise ShareError(NOT_ALLOWED_PATH)
    return path


def _refuse_links(part: Path, top: Path) -> None:
    """No symlink or reparse point on the path as given, or on any parent below `top`."""
    while part != part.parent and not _same(os.path.realpath(part), top):
        if is_link_or_reparse(os.lstat(part)):
            raise ShareError("Links can't be shared.")
        part = part.parent


def _check_in_clone(repo: LinkedRepo, top: Path, real: Path) -> None:
    """A worktree inside the clone also obeys the excludes by its path from the clone, so a
    `.git` file dropped into `secrets/` can't hide that folder's name."""
    clone = Path(os.path.realpath(repo.path))
    if _same(top, clone) or not real.is_relative_to(clone):
        return
    only_excludes = replace(repo, rules=RepoRules(exclude=repo.rules.exclude))
    if not is_shared(only_excludes, "", real.relative_to(clone).as_posix()):
        raise ShareError(RULES_KEEP)


def _pointer(file: Path, prefix: str) -> Path | None:
    """The local path a small git pointer file names, or None. Read as text; a network path is
    refused before anything touches it."""
    try:
        st = os.lstat(file)
        if is_link_or_reparse(st) or not stat.S_ISREG(st.st_mode) or st.st_size > MAX_POINTER_BYTES:
            return None
        text = file.read_text(encoding="utf-8").rstrip("\r\n")
    except (OSError, ValueError):
        return None
    value = text.removeprefix(prefix)
    if not text.startswith(prefix) or not value or "\0" in value or _is_remote(value):
        return None
    return Path(os.path.normpath(file.parent / value))


def worktree_of(top: Path, repos: list[LinkedRepo]) -> LinkedRepo | None:
    """The linked repo that `top` is a git worktree of, if both sides say so."""
    gitdir = _pointer(top / ".git", "gitdir: ")
    if gitdir is None:
        return None
    for repo in repos:
        home = os.path.realpath(os.path.join(repo.path, ".git", "worktrees"))
        if not _same(os.path.realpath(gitdir.parent), home):
            continue
        back = _pointer(gitdir / "gitdir", "")
        if back and _same(os.path.realpath(back), os.path.realpath(top / ".git")):
            return repo
    return None


def check_git(top: Path, rel: str) -> None:
    """Refuse a file git ignores (even if committed), flags as unchanged or filters.

    Raises:
        ShareError: it does, or git couldn't say.
    """
    try:
        ignored = run_git(top, ["check-ignore", "--no-index", "--", rel], ok_codes=(0, 1))
        listed = run_git(top, ["ls-files", "-v", "--", f":(icase,literal){rel}"])
        attributes = run_git(top, ["check-attr", "-z", "-a", "--", rel])
    except GitError as error:
        log.warning("share: %s", error)
        raise ShareError(GIT_FAILED) from error
    # `ls-files -v`: a lowercase tag is assume-unchanged, S is skip-worktree.
    flagged = any(line[0].islower() or line[0] == "S" for line in listed.splitlines())
    # -z gives path, attribute, value triples.
    if ignored or flagged or "filter" in attributes.split("\0")[1::3]:
        raise ShareError(GIT_KEEPS)
