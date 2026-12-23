"""The pull, in two halves that can't lose the owner's work.

`prepare` works out the new version in a worktree of its own while Signal still runs. A clash
shows there, so there is never anything to undo in the checkout. `switch` then moves the checkout
to it in one git command, which refuses up front when it would write over an uncommitted or
untracked file. Edits are never stashed or moved, so no interruption can lose them.
"""

import os
import shlex
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from signal_setup.update.deps import Deps, UpdateError, git, lock_hint
from signal_setup.update.signals import deferring

WORKTREE = Path(".setup") / "update-worktree"
BATCH = 200
# In .git while a merge, rebase or the like is open.
OPEN_MARKERS = ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD")


class CutOff(UpdateError):
    """git ended while it moved the checkout, so some files may be the new version's."""


@dataclass(frozen=True)
class Prepared:
    """A new version that fits.

    Attributes:
        before: The commit it was made from; it only fits while the checkout is still there.
        target: The upstream's newest commit, with the owner's own commits on top.
    """

    before: str
    target: str


def prepare(root: Path, deps: Deps) -> Prepared:
    """Work out the new version and check that it fits, without changing the checkout.

    Raises:
        UpdateError: The owner's commits or uncommitted files clash with it. The words name them.
    """
    if any((root / ".git" / name).exists() for name in OPEN_MARKERS):
        raise UpdateError("a merge or rebase is open in this checkout. Finish it first.")
    if hint := lock_hint(root):
        raise UpdateError(hint.strip())
    before, upstream = git(root, deps, "rev-parse", "HEAD", "@{upstream}").split()
    base = git(root, deps, "merge-base", before, upstream).strip()
    if base == before:
        target = upstream
    elif base == upstream:
        target = before
    else:
        _refuse_merges(root, deps, before, upstream)
        target = _rebased(root, deps, before, upstream)
    prepared = Prepared(before, target)
    _refuse_to_overwrite(root, deps, prepared)
    return prepared


def switch(root: Path, deps: Deps, prepared: Prepared) -> str:
    """Move the checkout to the prepared version, and return the commit it's at.

    A commit made since `prepare` is taken along; one made in the very moment git starts undoes
    the switch. A stop signal waits until git is done.

    Raises:
        CutOff: git was killed or failed on the way.
        UpdateError: It no longer fits (nothing changed), or a stop signal came.
    """
    if git(root, deps, "rev-parse", "HEAD").strip() != prepared.before:
        prepared = prepare(root, deps)
    if prepared.before == prepared.target:
        return prepared.target
    branch = git(root, deps, "symbolic-ref", "--short", "HEAD").strip()
    # Unlike `reset --keep`, this keeps what is staged.
    checkout = ("git", "checkout", "-q", "--no-overwrite-ignore", "-B", branch)
    with deferring() as stop:
        code, out = deps.run((*checkout, prepared.target), root, False)
        if left_out := _left_out(root, deps, branch, prepared):
            _undo(root, deps, (*checkout, left_out), f"{prepared.before}..{left_out}")
    if code != 0:
        words = f"git checkout failed.\n{out.strip()}{lock_hint(root)}"
        # The two ways it refuses before it writes anything.
        is_refusal = "Aborting" in out or "index.lock': File exists" in out
        raise UpdateError(words) if is_refusal else CutOff(words)
    stop.check()
    return prepared.target


def _left_out(root: Path, deps: Deps, branch: str, prepared: Prepared) -> str | None:
    """The commit the branch was moved off, when that isn't the one the new version is made from.

    The branch's own log tells: `checkout -B` can't be told to move it only from there.
    """
    log = ("git", "log", "-g", "-n", "2", "--format=%H", f"refs/heads/{branch}", "--")
    commits = deps.run(log, root, False)[1].split()
    if len(commits) != 2 or commits[0] != prepared.target or commits[1] == prepared.before:
        return None
    return commits[1]


def _undo(root: Path, deps: Deps, checkout: tuple[str, ...], commits: str) -> None:
    """Move back, with `checkout`, to the `commits` the switch left out, and end the update."""
    code, out = deps.run(checkout, root, False)
    if code == 0:
        raise UpdateError("a commit was made at the same moment. Run this again.")
    raise CutOff(
        f"a commit made at the same moment was left out. Run `git cherry-pick {commits}` to get "
        f"it back.\n{out.strip()}{lock_hint(root)}"
    )


def _refuse_merges(root: Path, deps: Deps, before: str, upstream: str) -> None:
    """Refuse when the owner's own commits hold a merge: a rebase drops what only it holds."""
    merges = git(root, deps, "log", "--merges", "--format=%h %s", f"{upstream}..{before}")
    if merges:
        raise UpdateError(
            "your own commits include a merge, and putting them on top of the new version could "
            "lose what it holds. Run `git pull --no-rebase`, then run this again: "
            f"{'; '.join(merges.splitlines())}"
        )


def _rebased(root: Path, deps: Deps, before: str, upstream: str) -> str:
    """The commit with the owner's own commits put on top of `upstream`."""
    with _worktree(root, deps, before) as worktree:
        rebase = ("git", "rebase", "--no-autostash", "--no-update-refs", upstream)
        code, out = deps.run(rebase, worktree, False)
        if code != 0:
            unmerged = _paths(git(worktree, deps, "diff", "--name-only", "--diff-filter=U", "-z"))
            if not unmerged:
                raise UpdateError(f"your own commits couldn't be put on top.\n{out.strip()}")
            raise UpdateError(
                "your own commits clash with the new version. Run `git pull --rebase` and fix the "
                f"clashes, then run this again: {', '.join(sorted(unmerged))}"
            )
        return git(worktree, deps, "rev-parse", "HEAD").strip()


@contextmanager
def _worktree(root: Path, deps: Deps, commit: str) -> Iterator[Path]:
    """A checkout of `commit` for the block. One left by an update that was killed goes first."""
    folder = root / WORKTREE

    def remove() -> None:
        shutil.rmtree(folder, ignore_errors=True)
        # Only this one: `prune` would also drop the owner's own on a drive that isn't mounted.
        # Forced twice, since one killed while git made it is still locked.
        deps.run(("git", "worktree", "remove", "-f", "-f", str(folder)), root, False)

    remove()
    try:
        git(root, deps, "worktree", "add", "--quiet", "--detach", str(folder), commit)
        yield folder
    finally:
        remove()


def _refuse_to_overwrite(root: Path, deps: Deps, prepared: Prepared) -> None:
    """Refuse when the switch would write over a file that isn't committed."""
    names, commits = (
        ("diff", "--name-only", "--no-renames", "-z"),
        (prepared.before, prepared.target),
    )
    changed = _paths(git(root, deps, *names, *commits))
    added = _paths(git(root, deps, *names, "--diff-filter=A", *commits))
    # A file on disk where the new version adds one is untracked. It may be ignored, and git
    # by itself doesn't mind overwriting those.
    clashing = changed & _paths(git(root, deps, *names, "HEAD"))
    in_the_way = {path for path in added if os.path.lexists(root / path)}
    # A folder there is work only as far as it holds files that aren't committed.
    folders = {path for path in in_the_way if _is_folder(root / path)}
    clashing |= in_the_way - folders
    for batch in _batches(folders):
        others = ("--literal-pathspecs", "ls-files", "--others", "-z", "--", *batch)
        clashing |= _paths(git(root, deps, *others))
    staged = _paths(git(root, deps, "diff", "--cached", "--name-only", "--no-renames", "-z"))
    done = _already_new(root, deps, clashing, staged, prepared.target)
    # What the owner put where a folder was is work, unless it's the new version's own file.
    done -= {path for path in done if (_in_place_of_folder(root, path) or path) not in done}
    if clashing := clashing - done:
        raise UpdateError(_clash_words(root, deps, clashing, staged, prepared.target))
    for batch in _batches(done - staged):
        # Told that these are done, git leaves the files alone.
        git(root, deps, "--literal-pathspecs", "add", "-f", "-A", "--", *batch)
    # And git's own word on it, for what the names don't show.
    deps.run(("git", "update-index", "-q", "--refresh"), root, False)
    git(root, deps, "read-tree", "-n", "-m", "-u", *commits)


def _is_folder(path: Path) -> bool:
    return path.is_dir() and not path.is_symlink()


def _in_place_of_folder(root: Path, path: str) -> str | None:
    """The file or link that is there instead of a folder `path` is in, or None."""
    for parent in reversed(PurePosixPath(path).parents[:-1]):
        if os.path.lexists(root / parent) and not _is_folder(root / parent):
            return str(parent)
    return None


def _clash_words(root: Path, deps: Deps, clashing: set[str], staged: set[str], target: str) -> str:
    """The files in the way and what to do, those a killed git cut off apart from the rest."""
    cut = {path for path in clashing - staged if _is_cut_off(root, deps, path, target)}
    known = _paths(git(root, deps, "ls-files", "-z"))
    lines = []
    if work := {_in_place_of_folder(root, path) or path for path in clashing - cut} - cut:
        lines.append(
            "the new version changes files you have uncommitted work in. Commit them or move them "
            f"away, then run this again: {', '.join(sorted(work))}"
        )
    if cut:
        lines.append(
            "these files are missing or only half there, as a killed git leaves them. If you "
            "didn't do that, run these, then run this again:"
        )
        for path in sorted(cut):
            # git would read a name with a pattern in it as one, and undo edits in other files.
            literal = f":(literal){path}" if set(path) & set("*?[:\\") else path
            # Both work from any folder.
            checkout = f"git -C {shlex.quote(str(root))} checkout -- {shlex.quote(literal)}"
            remove = f"rm -- {shlex.quote(str(root / path))}"
            lines.append(f"  {checkout if path in known else remove}")
    return "\n".join(lines)


def _is_cut_off(root: Path, deps: Deps, path: str, target: str) -> bool:
    """Whether the file is missing, or only the beginning of the new version's."""
    file = root / path
    if _in_place_of_folder(root, path):
        return False
    if not os.path.lexists(file):
        return True
    if file.is_symlink() or not file.is_file():
        return False
    # A blob that isn't there (the new version deletes the file) prints an error: no match.
    code, new = deps.run(("git", "cat-file", "blob", f"{target}:{path}"), root, False)
    found = file.read_bytes().replace(b"\r\n", b"\n")  # as the output comes back
    return code == 0 and new.encode("utf-8", "surrogateescape").startswith(found)


def _already_new(
    root: Path, deps: Deps, paths: set[str], staged: set[str], target: str
) -> set[str]:
    """The paths whose file is exactly the new version's, as a killed switch leaves them.

    One with something else staged isn't counted: that would be lost.
    """
    blobs = _blobs(git(root, deps, "ls-tree", "-r", "-z", target), 2)
    index = _blobs(git(root, deps, "ls-files", "-s", "-z"), 1)
    left = {path for path in paths if path not in staged or index.get(path) == blobs.get(path)}
    files = {path for path in left if (root / path).is_file() and not (root / path).is_symlink()}
    done = {path for path in left if path not in blobs and not os.path.lexists(root / path)}
    for batch in _batches(files):
        hashes = git(root, deps, "hash-object", "--", *batch).split()
        done |= {
            path for path, found in zip(batch, hashes, strict=True) if blobs.get(path) == found
        }
    return done


def _blobs(listed: str, column: int) -> dict[str, str]:
    """Each path's blob, from `ls-tree` or `ls-files -s`, which have it in different columns."""
    rows = (row.partition("\t") for row in listed.split("\0") if row)
    return {path: about.split()[column] for about, _, path in rows}


def _batches(paths: set[str]) -> Iterator[list[str]]:
    """The paths in lists short enough for one command line."""
    ordered = sorted(paths)
    for start in range(0, len(ordered), BATCH):
        yield ordered[start : start + BATCH]


def _paths(listed: str) -> set[str]:
    return {path for path in listed.split("\0") if path}
