"""The shapes inside a Listing that the collect and place side works with (plan, T2).

Every path is absolute, written as the old PC writes it. A sha is the full hex. Text that isn't
UTF-8 is read with `surrogateescape`. All but `Note` counts in the listing's digest, so nothing
in them may change when the repository hasn't.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Checkout:
    """A repository's main folder, or one linked worktree."""

    path: str
    branch: str | None  # "main", without refs/heads/; None: detached head
    head: str | None  # HEAD's commit; None: no commit yet
    dirty: str | None  # the snapshot commit; None: nothing changed or new
    had_staged: bool  # some changes were staged: a checklist line says the split is gone


@dataclass(frozen=True)
class Branch:
    """A local branch and its upstream."""

    name: str  # without refs/heads/
    sha: str
    remote: str | None  # branch.<name>.remote; None: no upstream
    merge: str | None  # branch.<name>.merge, e.g. "refs/heads/main"


@dataclass(frozen=True)
class Remote:
    """A configured remote."""

    name: str
    url: str  # without any user:password@


@dataclass(frozen=True)
class Stash:
    """One stash entry."""

    sha: str
    message: str  # as `git stash list` shows it after "stash@{n}: "


@dataclass(frozen=True)
class RepoInfo:
    """One git repository of the old PC, as its snapshot describes it."""

    part: str  # "signal" or "git:<name>", as in backup's sources
    main: Checkout  # .branch is what an absent repo gets checked out
    worktrees: tuple[Checkout, ...]  # sorted by path; a missing or prunable one is a note instead
    branches: tuple[Branch, ...]  # sorted by name
    tags: dict[str, str]  # name -> the ref's own sha (the tag object for an annotated one)
    stashes: tuple[Stash, ...]  # newest first, stash@{0} first
    remotes: tuple[Remote, ...]  # sorted by name
    exclude: str  # .git/info/exclude; "" when there is none


@dataclass(frozen=True)
class Roots:
    """One PC's folders; each PC makes its own, only the old one's travels."""

    platform: str  # sys.platform: "win32" or "linux", as backup's `platform`
    repo_root: str  # the Signal checkout; its parent is worked out from this
    home: str
    # part id -> its path: every part of `backup sources` that exists, plus "keyforge:model" and
    # "keyforge:users" when `keyforge check` names them
    parts: dict[str, str]


@dataclass(frozen=True)
class Note:
    """A checklist line only the old PC can write."""

    id: str  # stable across collects, e.g. "not-going:<name>", "link:<part>/<rel>"
    words: str  # never a secret or a config value
    command: str | None
