"""zerg unit worktrees: snapshot, per-unit worktrees, owned-change collection and cleanup.

Snapshots the manager's working tree into a commit on no branch, gives each code unit a
detached worktree of it, copies a finished unit's owned changes back (refusing any it doesn't
own) and removes the worktrees. Shells out to git only.
"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from unit_graph import is_owned

SNAPSHOT_MESSAGE = "zerg snapshot (on no branch; never landed)"
# commit-tree needs an identity; the snapshot is a throwaway object on no branch.
SNAPSHOT_IDENTITY = {
    "GIT_AUTHOR_NAME": "zerg",
    "GIT_AUTHOR_EMAIL": "zerg@localhost",
    "GIT_COMMITTER_NAME": "zerg",
    "GIT_COMMITTER_EMAIL": "zerg@localhost",
}


ROOT_PREFIX = "zerg-"


class WorktreeError(RuntimeError):
    """A git step failed; the message holds git's stderr."""


def _git(cwd: Path, *args: str, env: dict[str, str] | None = None) -> str:
    """Run `git -C cwd args` and return stdout; raise WorktreeError on a non-zero exit."""
    done = subprocess.run(
        ["git", "-C", str(cwd), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, **env} if env else None,
    )
    if done.returncode != 0:
        raise WorktreeError(f"git {args[0]}: {done.stderr.strip()}")
    return done.stdout


def _snapshot(base: Path) -> str:
    """A commit of `base`'s working tree (untracked files included) on no branch.

    Uses a temporary index, so HEAD, the branch and the real index never change.
    """
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp, "index").resolve())}
        _git(base, "read-tree", "HEAD", env=env)
        _git(base, "add", "-A", env=env)
        tree = _git(base, "write-tree", env=env).strip()
        # No signing flags: the repo's own config decides.
        commit = _git(
            base,
            "commit-tree",
            tree,
            "-p",
            "HEAD",
            "-m",
            SNAPSHOT_MESSAGE,
            env={**env, **SNAPSHOT_IDENTITY},
        )
    return commit.strip()


def _ensure_ignored(base: Path, root: Path) -> None:
    """Make git ignore `root` when it sits inside `base`, through the clone's info/exclude.

    The snapshot's `add -A` must never pick up unit worktrees, and info/exclude is local.
    """
    root, base = root.resolve(), base.resolve()
    if base not in root.parents:
        return
    probe = subprocess.run(
        ["git", "-C", str(base), "check-ignore", "-q", str(root / "probe")], capture_output=True
    )
    if probe.returncode == 0:
        return
    common = Path(_git(base, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    exclude = common / "info" / "exclude"
    exclude.parent.mkdir(parents=True, exist_ok=True)
    with exclude.open("a", encoding="utf-8") as handle:
        handle.write(f"\n/{root.relative_to(base).as_posix()}/\n")


def _check_root(base: Path, root: Path) -> None:
    """Refuse a root that isn't a zerg-* folder, or that is the base or one of its parents.

    Cleanup force-removes worktrees under the root, so it must never cover other agents'.
    """
    inside, home = root.resolve(), base.resolve()
    # The resolved name, so a zerg-* link (junction or symlink) to another folder is refused.
    if not inside.name.startswith(ROOT_PREFIX):
        raise WorktreeError(f"root {root} must be a folder named {ROOT_PREFIX}<slug>")
    if inside == home or inside in home.parents:
        raise WorktreeError(f"root {root} can't be the base or a parent of it")


def create_worktrees(base: Path, root: Path, unit_ids: list[str]) -> dict[str, Any]:
    """Snapshot `base` once and add a detached worktree per id at root/<id>.

    Returns {"ok": True, "snapshot": sha, "worktrees": {id: absolute path}}. An existing
    worktree at root/<id> (a retry) is removed first. Raises WorktreeError.
    """
    _check_root(base, root)
    root.mkdir(parents=True, exist_ok=True)
    _ensure_ignored(base, root)
    sha = _snapshot(base)
    paths: dict[str, str] = {}
    for uid in unit_ids:
        target = root / uid
        if target.exists():
            _git(base, "worktree", "remove", "--force", str(target))
        _git(base, "worktree", "add", "--detach", str(target), sha)
        paths[uid] = str(target.resolve())
    return {"ok": True, "snapshot": sha, "worktrees": paths}


def _changes(worktree: Path, snapshot: str) -> list[tuple[str, str]]:
    """(status letter, path) for everything the worktree changed since `snapshot`."""
    _git(worktree, "add", "-A")
    out = _git(worktree, "diff", "--cached", "--name-status", "--no-renames", "-z", snapshot)
    parts = out.split("\0")
    return [(parts[i][:1], parts[i + 1]) for i in range(0, len(parts) - 1, 2)]


def collect(owns: list[str], worktree: Path, snapshot: str, into: Path) -> dict[str, Any]:
    """Copy the worktree's changes since `snapshot` into `into` when every one is owned.

    Returns ok True with the copied and deleted paths, or ok False with the unowned paths in
    `outside` and nothing written.
    """
    try:
        return _collect(owns, worktree, snapshot, into)
    except OSError as error:
        raise WorktreeError(f"couldn't merge {error.filename or worktree}: {error}") from error


def _collect(owns: list[str], worktree: Path, snapshot: str, into: Path) -> dict[str, Any]:
    """collect's work; may raise OSError (a lock, a dangling link)."""
    changes = _changes(worktree, snapshot)
    outside = [path for _, path in changes if not is_owned(path, owns)]
    if outside:
        return {"ok": False, "copied": [], "deleted": [], "outside": outside}
    copied, deleted = [], []
    for status, path in changes:
        if status == "D":
            (into / path).unlink(missing_ok=True)
            deleted.append(path)
            continue
        (into / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(worktree / path, into / path, follow_symlinks=False)
        copied.append(path)
    return {"ok": True, "copied": copied, "deleted": deleted, "outside": []}


def _detached_paths(listing: str) -> list[Path]:
    """Paths of the worktrees `git worktree list --porcelain` marks detached.

    Zerg only makes detached ones; a branch worktree under the root is someone else's.
    """
    found = []
    for block in listing.replace("\r\n", "\n").split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("worktree ") and "detached" in lines:
            found.append(Path(lines[0][len("worktree ") :]))
    return found


def remove_worktrees(base: Path, root: Path) -> dict[str, Any]:
    """Remove the detached git worktrees of `base` under `root`, prune, and drop `root` if empty.

    Refuses a root that isn't a zerg-* folder. Returns {"ok": True, "removed": [paths]}.
    Raises WorktreeError.
    """
    _check_root(base, root)
    inside = root.resolve()
    removed = []
    for path in _detached_paths(_git(base, "worktree", "list", "--porcelain")):
        if inside in path.resolve().parents:
            _git(base, "worktree", "remove", "--force", str(path))
            removed.append(str(path))
    _git(base, "worktree", "prune")
    if root.exists() and not any(root.iterdir()):
        root.rmdir()
    return {"ok": True, "removed": removed}
