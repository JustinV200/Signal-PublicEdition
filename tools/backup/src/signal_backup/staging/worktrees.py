"""The files a repo's checkouts hold that no commit does, and the record restore reads."""

import json
import os
import re
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from signal_backup.errors import BackupError
from signal_backup.staging.git import Bundle, is_private_branch, run_git, try_git

# A private job's worktree folder (tools/sessions).
PRIVATE_FOLDER = re.compile(r"private-s-[0-9a-f]{8}")


@dataclass(frozen=True)
class Worktree:
    """One checkout of a repo. `branch` is "" when its HEAD is detached."""

    path: Path
    head: str
    branch: str


def list_worktrees(repo: Path) -> list[Worktree]:
    """All the repo's checkouts, the main one first. A folder may be away (a deleted worktree,
    an unplugged drive): its HEAD still counts.

    Raises:
        BackupError: git failed.
    """
    found: list[Worktree] = []
    blocks = run_git(repo, "worktree", "list", "--porcelain", "-z").split("\0\0")
    for number, block in enumerate(blocks):
        fields = dict(line.partition(" ")[::2] for line in block.split("\0") if line)
        if "worktree" not in fields or "bare" in fields:
            continue
        # A submodule's first entry names its git folder, not the checkout.
        path = repo if number == 0 else Path(fields["worktree"])
        # By folder too: the agent may have switched it to another branch. Never the main
        # checkout: it's the repo itself, whatever branch it's on.
        is_private = is_private_branch(fields.get("branch", "")) or PRIVATE_FOLDER.fullmatch(
            path.name
        )
        if number and is_private:
            continue
        found.append(Worktree(path, fields.get("HEAD", ""), fields.get("branch", "")))
    return found


def _listed(folder: Path, *args: str) -> list[str]:
    return [name for name in run_git(folder, *args).split("\0") if name]


def changed_paths(
    worktree: Path, skip: set[str], is_rebuilt: Callable[[Path, Path], bool]
) -> list[Path]:
    """Files that differ from HEAD and still exist, and untracked files that aren't ignored.

    An untracked file a program remakes (`is_rebuilt(path, worktree)`) isn't wanted; a tracked
    one that changed always is. A folder comes back for an embedded repo or a changed
    submodule, unless it's in `skip` (the other checkouts, normcased). A repo with no commit
    gives all its files.

    Raises:
        BackupError: git failed.
    """
    tracked: list[str] = []
    listing = ["ls-files", "-o", "--exclude-standard", "-z"]
    if try_git(worktree, "rev-parse", "-q", "--verify", "HEAD").code != 0:
        listing.insert(1, "-c")
    else:
        # diff would otherwise rewrite the index to refresh its timestamps.
        quiet = ("-c", "diff.autoRefreshIndex=false")
        tracked = _listed(worktree, *quiet, "diff", "--name-only", "-z", "HEAD")
    paths = [worktree / name.rstrip("/") for name in tracked]
    others = (worktree / name.rstrip("/") for name in _listed(worktree, *listing))
    paths += [path for path in others if not is_rebuilt(path, worktree)]
    # A name that isn't UTF-8 came through git with replacement characters, so it seems gone;
    # it's kept so that it gets named.
    return [
        path
        for path in dict.fromkeys(paths)
        if (os.path.lexists(path) or "\ufffd" in str(path)) and os.path.normcase(path) not in skip
    ]


def unnamable(worktrees: list[Worktree], is_covered: Callable[[Path], bool]) -> list[str]:
    """Problems for linked worktrees whose folder name isn't UTF-8: git's output gives it with
    replacement characters, so the folder can't be found. A tree part still saves one inside it.
    """
    return [
        f"not backed up, the folder's name isn't UTF-8: {w.path}"
        for w in worktrees
        if "\ufffd" in str(w.path) and not is_covered(w.path)
    ]


@dataclass(frozen=True)
class Sorting:
    """How the snapshot's lists see a path.

    Attributes:
        is_covered: A tree part holds it.
        is_rebuilt: See `changed_paths`.
        is_dropped: An exclude line keeps it out of the tree that holds it.
    """

    is_covered: Callable[[Path], bool]
    is_rebuilt: Callable[[Path, Path], bool]
    is_dropped: Callable[[Path], bool]


def worktree_roots(
    worktrees: list[Worktree], sorting: Sorting
) -> tuple[dict[Path, list[Path]], list[str]]:
    """What to back up as it is from each checkout, by checkout, and what went wrong.

    A checkout no tree part has gives all its changed files, and a linked one its whole
    .scratch folder. A covered one gives just the changed files an exclude line drops. One
    that fails costs only itself.

    Raises:
        BackupError: git couldn't be run.
    """
    everyone = {os.path.normcase(w.path) for w in worktrees}
    roots: dict[Path, list[Path]] = {}
    problems: list[str] = []
    for number, worktree in enumerate(worktrees):
        if not worktree.path.is_dir():
            continue
        covered = sorting.is_covered(worktree.path)
        try:
            found = changed_paths(worktree.path, everyone, sorting.is_rebuilt)
        except (BackupError, OSError) as error:
            found = []
            # A covered copy that was kept whole lost nothing.
            if not covered or sorting.is_dropped(worktree.path / ".git"):
                problems.append(f"{worktree.path}: {error}")
        if covered:
            found = [path for path in found if sorting.is_dropped(path)]
        elif number and (scratch := worktree.path / ".scratch").is_dir():
            # restic saves a link as a link, so a linked .scratch is taken where it leads.
            found.append(Path(os.path.realpath(scratch)))
        if found or not covered:
            roots[worktree.path] = found
    return roots, problems


def _record_of(worktree: Worktree) -> dict:
    record = {
        "path": str(worktree.path),
        "branch": worktree.branch,
        "head": worktree.head,
        "status": [],
    }
    if worktree.path.is_dir():
        done = try_git(worktree.path, "status", "--porcelain", "-z")
        if done.code != 0:
            return {**record, "unreadable": True}
        record["status"] = [name for name in done.out.split("\0") if name]
    return record


def write_record(out: Path, repo: Path, bundle: Bundle, worktrees: list[Worktree]) -> None:
    """Write staging/git/<name>.json.

    Raises:
        BackupError: git failed.
        OSError: The file couldn't be written.
    """
    url = try_git(repo, "config", "--get", "remote.origin.url").out.strip()
    record = {
        "remote_url": re.sub(r"(://)[^/@]*@", r"\1", url),
        "default_sha": bundle.default_sha,
        "refs": bundle.refs,
        "worktrees": [_record_of(w) for w in worktrees],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(record, indent=1), encoding="utf-8")
