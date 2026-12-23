"""Making one checkout of the new PC hold what the old PC's held: commit, branch, loose files.

What's here and would be written over is copied first, and a commit that would fall off its
branch gets a branch of its own, so a late commit or edit never blocks the move.
"""

import os
import shutil
from pathlib import Path

from signal_fleet.gitwork import commit_of, git_names, is_ancestor, run_git, worktrees
from signal_fleet.move import Checkout
from signal_fleet.payload import native


def free_branch(repo: Path, wanted: str, sha: str) -> str:
    """`wanted`, or wanted-2 and on: the first name that's free or already at `sha`."""
    name, number = wanted, 1
    while commit_of(repo, f"refs/heads/{name}") not in (None, sha):
        number += 1
        name = f"{wanted}-{number}"
    return name


def _copy(source: Path, kept: Path) -> None:
    free, number = kept, 1
    while os.path.lexists(native(free)):
        number += 1
        free = kept.with_name(f"{kept.name}.{number}")
    os.makedirs(native(free.parent), mode=0o700, exist_ok=True)
    if os.path.isdir(native(source)) and not os.path.islink(native(source)):
        shutil.copytree(native(source), native(free), symlinks=True)
    else:
        shutil.copy2(native(source), native(free), follow_symlinks=False)


def _at_risk(folder: Path, checkout: Checkout, head: str | None) -> set[str]:
    """Files here that aren't as HEAD has them and that the old PC's state would write over."""
    # Windows takes notes.txt and Notes.TXT for one file, so it would be written over.
    fold = str.casefold if os.name == "nt" else str
    incoming = set()
    for commit in (checkout.head, checkout.dirty):
        if commit:
            listed = git_names(folder, "ls-tree", "-r", "--name-only", "-z", commit)
            incoming.update(map(fold, listed))
    above = {name.rsplit("/", n)[0] for name in incoming for n in range(1, name.count("/") + 1)}
    risk = (
        set(git_names(folder, "diff", "--name-only", "--no-renames", "-z", head)) if head else set()
    )
    for name in git_names(folder, "ls-files", "--others", "-z"):
        name = name.rstrip("/")
        parts = fold(name).split("/")
        under_a_file = any("/".join(parts[:n]) in incoming for n in range(1, len(parts) + 1))
        if under_a_file or fold(name) in above:
            risk.add(name)
    return risk


def _save_commits(folder: Path, checkout: Checkout, migration: str) -> list[str]:
    """Branch off any commit here that the move would leave without one."""
    tips = [commit_of(folder, "HEAD")]
    if checkout.branch:
        tips.append(commit_of(folder, f"refs/heads/{checkout.branch}"))
    named = []
    for tip in dict.fromkeys(filter(None, tips)):
        if checkout.head and is_ancestor(folder, tip, checkout.head):
            continue
        name = free_branch(folder, f"before-move-{migration}", tip)
        run_git(folder, "update-ref", f"refs/heads/{name}", tip)
        named.append(f"{folder}: this PC's own commits are on the branch {name}")
    return named


def _switch(folder: Path, checkout: Checkout) -> list[str]:
    """Point HEAD at the branch, or detach it."""
    if checkout.branch:
        ref = f"refs/heads/{checkout.branch}"
        listed = run_git(folder, "worktree", "list", "--porcelain", "-z")[1]
        elsewhere = [
            block
            for block in listed.decode("utf-8", "surrogateescape").split("\0\0")
            if f"\0branch {ref}" in block
            and os.path.realpath(block.split("\0")[0].removeprefix("worktree "))
            != os.path.realpath(folder)
        ]
        if not elsewhere:
            run_git(folder, "symbolic-ref", "HEAD", ref)
            return []
    if checkout.head:
        run_git(folder, "update-ref", "--no-deref", "HEAD", checkout.head)
    if not checkout.branch:
        return []
    return [f"{folder}: {checkout.branch} is checked out elsewhere here, so HEAD is detached"]


def apply_state(folder: Path, checkout: Checkout, migration: str, replaced: Path) -> list[str]:
    """Give the checkout at `folder` the old PC's commit and loose files; returns lines to name.

    Raises:
        GitError: git couldn't do it.
        OSError: a file to keep couldn't be copied; nothing was written over yet.
    """
    head = commit_of(folder, "HEAD")
    named = _save_commits(folder, checkout, migration)
    for name in sorted(_at_risk(folder, checkout, head)):
        if os.path.lexists(native(folder / name)):
            _copy(folder / name, replaced / name)
    named += _switch(folder, checkout)
    if checkout.head:
        run_git(folder, "reset", "-q", "--hard", checkout.head)
    if checkout.dirty:
        run_git(folder, "restore", f"--source={checkout.dirty}", "--worktree", "--", ".")
    return named


def _ref_at(repo: Path, under: str, sha: str) -> str:
    """The ref below `under` that is at `sha`, or the sha itself."""
    found = run_git(repo, "for-each-ref", f"--points-at={sha}", "--format=%(refname)", under)[1]
    return next(iter(found.decode("utf-8", "replace").split()), sha)


def _free_folder(repo: Path, wanted: str) -> str:
    """`wanted`-from-old-pc, or -2 and on: a folder that isn't there and git doesn't list."""
    listed = {os.path.normcase(os.path.normpath(p)) for group in worktrees(repo) for p in group}
    name, number = f"{wanted}-from-old-pc", 1
    while os.path.lexists(name) or os.path.normcase(os.path.normpath(name)) in listed:
        number += 1
        name = f"{wanted}-from-old-pc-{number}"
    return name


def shell_quoted(text: str) -> str:
    """`text` quoted for a printed command: single quotes if `$` or a backtick would expand."""
    mark = "'" if ("$" in text or "`" in text) and "'" not in text else '"'
    return f"{mark}{text}{mark}"


def where_work_is(repo: Path, wanted: Checkout, migration: str) -> str:
    """For a checkout that isn't placed: a command that gets the old PC's work.

    The command makes a new folder, so it writes over nothing, here or anywhere.
    """
    sha = wanted.dirty or wanted.head
    if not sha:
        return "it had no commit, so copy its files by hand from the old PC"
    under = f"refs/fleet/{migration}/" + ("dirty/" if wanted.dirty else "")
    ref = _ref_at(repo, under, sha)
    held = "commits and loose files" if wanted.dirty else "commits"
    at, to = shell_quoted(str(repo)), shell_quoted(_free_folder(repo, wanted.path))
    return (
        f"the old PC's {held} are at {ref}; to get them in a folder of their own, run "
        f'`git -C {at} worktree add --detach {to} "{ref}"`'
    )
