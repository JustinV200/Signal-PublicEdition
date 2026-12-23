"""The old PC's side of git: describe a repository and keep its loose work under temporary refs.

Nothing the owner sees changes: not the index, not a file, not a branch. Changed and new files go
into a commit made through a copy of the index, held by a ref under refs/fleet/.
"""

import os
import re
import shutil
import stat
import tempfile
from pathlib import Path

from signal_fleet.gitwork.git import GitError, commit_of, git_names, git_path, git_text, run_git
from signal_fleet.move import Branch, Checkout, Remote, RepoInfo, Stash

SCRATCH = ".scratch"
REFS = "refs/fleet"
_GITLINK = "160000"
# A password anywhere, or (for http) a token written as the user name.
_USERINFO = re.compile(r"^((?:https?://)[^/@]*@|([a-z+]+://)[^/@:]*:[^/@]*@)", re.IGNORECASE)


def worktrees(repo: Path) -> tuple[list[str], list[str]]:
    """The linked worktrees of `repo`: those that are there, and those that are gone."""
    records = run_git(repo, "worktree", "list", "--porcelain", "-z")[1]
    there, gone = [], []
    blocks = records.decode("utf-8", "surrogateescape").split("\0\0")
    for block in blocks[1:]:  # the first is the main folder
        lines = block.strip("\0").split("\0")
        if not lines[0].startswith("worktree "):
            continue
        path = os.path.normpath(lines[0].removeprefix("worktree "))
        prunable = any(line.startswith("prunable") for line in lines)
        (gone if prunable or not os.path.isdir(path) else there).append(path)
    return sorted(there), sorted(gone)


def submodules(checkout: Path) -> list[str]:
    """The paths of the checkout's submodules, whose own content isn't carried."""
    staged = git_names(checkout, "ls-files", "-s", "-z")
    return [line.split("\t", 1)[1] for line in staged if line.startswith(_GITLINK)]


def nested_repos(checkout: Path) -> list[str]:
    """Folders in the checkout that are repositories of their own and aren't ignored."""
    others = git_names(checkout, "ls-files", "--others", "--exclude-standard", "-z")
    return [name.rstrip("/") for name in others if name.endswith("/")]


def carried_files(checkout: Path) -> set[str]:
    """The files git takes to the new PC: tracked, and new unignored outside .scratch/."""
    tracked = git_names(checkout, "ls-files", "-z")
    others = git_names(checkout, "ls-files", "--others", "--exclude-standard", "-z")
    new = [name for name in others if name.split("/")[0] != SCRATCH and not name.endswith("/")]
    return set(tracked) | set(new)


def ignored_files(checkout: Path) -> list[str]:
    """The ignored files of the checkout, which stay unless something else takes them."""
    return git_names(checkout, "ls-files", "--others", "--ignored", "--exclude-standard", "-z")


def _show_hidden_changes(checkout: Path, env: dict[str, str]) -> None:
    """Unset "assume unchanged" and "skip worktree" in the copied index, or `add` passes by."""
    hidden = git_names(checkout, "ls-files", "-v", "-z", env=env)
    for line in hidden:
        tag, name = line[0], line[2:]
        if tag.islower():
            run_git(checkout, "update-index", "--no-assume-unchanged", "--", name, env=env)
        if tag.upper() == "S" and (checkout / name).exists():
            run_git(checkout, "update-index", "--no-skip-worktree", "--", name, env=env)


def _unreadable(path: Path) -> bool:
    """Whether this is a file git can't take: locked, no right to read it, or not a file at all."""
    try:
        mode = path.lstat().st_mode
        if stat.S_ISREG(mode):
            with open(path, "rb") as file:
                while file.read(1 << 20):
                    pass
    except FileNotFoundError:
        return False  # deleted, which git records
    except OSError:
        return True
    return not (stat.S_ISREG(mode) or stat.S_ISLNK(mode) or stat.S_ISDIR(mode))


def _add_all(checkout: Path, env: dict[str, str]) -> list[str]:
    """`git add -A` but for nested repositories and files it can't read; returns the latter."""

    def add(left: list[str]) -> None:
        skips = [f":(exclude,literal){name}" for name in left]
        run_git(checkout, "add", "-A", "--", ".", *skips, env=env)

    nested = nested_repos(checkout)
    try:
        add(nested)
        return []
    except GitError:
        changed = ("ls-files", "--others", "--modified", "--exclude-standard", "-z")
        names = dict.fromkeys(git_names(checkout, *changed, env=env))
        bad = [name for name in names if _unreadable(checkout / name)]
        if not bad:
            raise
        add(nested + bad)
        return bad


def _dirty_commit(checkout: Path, head: str | None, left: list[str]) -> str | None:
    """A commit holding the working folder as it is, or None when it's the same as HEAD.

    Files git can't read stay out of it and are added to `left` by their full paths.
    """
    with tempfile.TemporaryDirectory(prefix="fleet-index-") as folder:
        index = Path(folder) / "index"
        env = {"GIT_INDEX_FILE": str(index)}
        real = git_path(checkout, "index")
        if real.is_file():
            # The copy keeps force-added files; copy2 keeps the time git compares files with.
            shutil.copy2(real, index)
        elif head:
            run_git(checkout, "read-tree", head, env=env)
        _show_hidden_changes(checkout, env)
        left += [str(checkout / name) for name in _add_all(checkout, env)]
        tree = git_text(checkout, "write-tree", env=env)
    base = f"{head}^{{tree}}" if head else None
    empty = git_text(checkout, "hash-object", "-t", "tree", "--stdin", stdin=b"")
    if tree == (git_text(checkout, "rev-parse", base) if base else empty):
        return None
    parents = ["-p", head] if head else []
    return git_text(checkout, "commit-tree", tree, *parents, "-m", "fleet snapshot")


def _has_staged(checkout: Path, head: str | None) -> bool:
    if head is None:
        return bool(git_names(checkout, "ls-files", "-z"))
    return run_git(checkout, "diff", "--cached", "--quiet", head, ok=(0, 1))[0] == 1


def _checkout(path: str, left: list[str]) -> Checkout:
    folder = Path(path)
    head = commit_of(folder, "HEAD")
    code, ref = run_git(folder, "symbolic-ref", "-q", "HEAD", ok=(0, 1))
    branch = ref.decode("utf-8", "surrogateescape").strip() if code == 0 else None
    return Checkout(
        path=path,
        branch=branch.removeprefix("refs/heads/") if branch else None,
        head=head,
        dirty=_dirty_commit(folder, head, left),
        had_staged=_has_staged(folder, head),
    )


def _config(repo: Path, key: str) -> str | None:
    code, out = run_git(repo, "config", "--get", key, ok=(0, 1))
    return out.decode("utf-8", "surrogateescape").rstrip("\n") if code == 0 else None


def _refs(repo: Path, prefix: str) -> list[tuple[str, str]]:
    listed = git_text(repo, "for-each-ref", "--format=%(refname)%09%(objectname)", prefix)
    pairs = [line.split("\t") for line in listed.split("\n") if line]
    return [(name.removeprefix(prefix + "/"), sha) for name, sha in pairs]


def _branches(repo: Path) -> tuple[Branch, ...]:
    return tuple(
        Branch(name, sha, _config(repo, f"branch.{name}.remote"),
               _config(repo, f"branch.{name}.merge"))
        for name, sha in sorted(_refs(repo, "refs/heads"))
    )  # fmt: skip


def _stashes(repo: Path) -> tuple[Stash, ...]:
    if commit_of(repo, "refs/stash") is None:
        return ()
    listed = git_names(repo, "stash", "list", "-z", "--format=%H%x09%gs")
    return tuple(Stash(*line.strip("\n").split("\t", 1)) for line in listed)


def _remotes(repo: Path) -> tuple[Remote, ...]:
    found = []
    for name in sorted(git_text(repo, "remote").split("\n")):
        url = _config(repo, f"remote.{name}.url") if name else None
        if url:
            found.append(Remote(name, without_password(url)))
    return tuple(found)


def without_password(url: str) -> str:
    """The remote's URL without a password or an http token."""
    match = _USERINFO.match(url)
    if not match:
        return url
    scheme = url[: url.index("://") + 3]
    return scheme + url[match.end() :]


def _exclude(repo: Path) -> str:
    file = git_path(repo, "info/exclude")
    return file.read_bytes().decode("utf-8", "surrogateescape") if file.is_file() else ""


def drop_temp_refs(repo: Path, migration: str) -> None:
    """Remove the refs fleet made for this migration."""
    for name, _ in _refs(repo, f"{REFS}/{migration}"):
        run_git(repo, "update-ref", "-d", f"{REFS}/{migration}/{name}")


def _keep(repo: Path, migration: str, info: RepoInfo) -> None:
    """Point temporary refs at everything a bundle of the branches wouldn't hold."""
    wanted = {}
    for n, checkout in enumerate((info.main, *info.worktrees)):
        if checkout.dirty:
            wanted[f"dirty/{n}"] = checkout.dirty
        if checkout.branch is None and checkout.head:
            wanted[f"head/{n}"] = checkout.head
    wanted.update({f"stash/{n}": stash.sha for n, stash in enumerate(info.stashes)})
    for name, sha in wanted.items():
        run_git(repo, "update-ref", f"{REFS}/{migration}/{name}", sha)


def snapshot_repo(
    repo: Path, migration: str, part: str = "signal", left: list[str] | None = None
) -> RepoInfo | None:
    """Describe the repository at `repo` and keep its loose work under temporary refs.

    Returns None for a repository with no commit and no files.

    Args:
        left: Gets the full path of every file git couldn't read, which the move leaves.

    Raises:
        GitError: git couldn't read it (a damaged repository).
    """
    left = [] if left is None else left
    drop_temp_refs(repo, migration)
    linked, _ = worktrees(repo)
    info = RepoInfo(
        part=part,
        main=_checkout(str(repo), left),
        worktrees=tuple(_checkout(path, left) for path in linked),
        branches=_branches(repo),
        tags=dict(sorted(_refs(repo, "refs/tags"))),
        stashes=_stashes(repo),
        remotes=_remotes(repo),
        exclude=_exclude(repo),
    )
    checkouts = (info.main, *info.worktrees)
    if not info.branches and not info.tags and not any(c.head or c.dirty for c in checkouts):
        return None
    _keep(repo, migration, info)
    return info
