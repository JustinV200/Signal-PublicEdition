"""One repository on the new PC: checked before "ready", placed after the handover.

Placing keeps a small journal in the repository's git folder: which step is running (so that
locks left by our own killed git can be removed), which are done, and the lines to name.
"""

import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path

from signal_fleet.gitwork import (
    GitError,
    commit_of,
    drop_temp_refs,
    fetch_bundle,
    git_names,
    git_path,
    git_text,
    is_ancestor,
    run_git,
    verify_bundle,
    worktrees,
)
from signal_fleet.move import Branch, Checkout, RepoInfo
from signal_fleet.paths import save_json
from signal_fleet.place.checkout import apply_state, free_branch, shell_quoted, where_work_is
from signal_fleet.place.refcheck import check_repo
from signal_fleet.place.targets import safe_name


def prepare_repo(repo: RepoInfo, bundle: Path, target: Path, migration: str) -> list[str]:
    """Check that `repo` can be placed at `target`; returns the problems.

    A repository that's there gets the commits under refs/fleet/; nothing else changes.

    Raises:
        Refused: the repository holds a name that can't be used.
    """
    check_repo(repo)
    try:
        if not (target / ".git").exists():
            if target.is_file():
                return [f"{target} is a file, where a repository goes"]
            try:
                verify_bundle(bundle)
            except GitError as error:
                return [_unfetched(target, error)]
            return []
        if git_path(target, "index.lock").exists() and not _journal(target, migration)["running"]:
            return [f"git is running in {target}, or left index.lock behind"]
        _fetch(target, bundle, migration)
        head = commit_of(target, "HEAD")
        wanted = repo.main.head
        if head and not (wanted and is_ancestor(target, head, wanted)):
            return [f"{target} has commits the old PC doesn't; push or pull until it has them"]
        for extra in ((), ("--cached",)):
            if head and run_git(target, "diff", "--quiet", *extra, "HEAD", ok=(0, 1))[0]:
                return [
                    f"{target} has changed files: run `git stash -u` there, then run this again"
                ]
    except GitError as error:
        return [_unfetched(target, error)]
    return []


def _unfetched(target: Path, error: GitError) -> str:
    return (
        f"{target}: the old PC's commits can't be read ({error}). If it's a shallow clone "
        "there, run `git fetch --unshallow` in it first"
    )


def _journal_file(target: Path, migration: str) -> Path:
    return git_path(target, f"fleet-{migration}.json")


def _journal(target: Path, migration: str) -> dict:
    try:
        return json.loads(_journal_file(target, migration).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"running": None, "done": [], "named": []}


def _fetch(target: Path, bundle: Path, migration: str) -> None:
    """Fetch the bundle with the journal saying so, so that a killed run's locks are removed."""
    journal = _journal(target, migration)
    if journal["running"]:
        _drop_locks(target)
    save_json(_journal_file(target, migration), {**journal, "running": "fetch"})
    try:
        fetch_bundle(target, bundle, migration)
    except GitError:
        # git is dead and has cleaned up; a lock that's still there isn't ours to remove.
        save_json(_journal_file(target, migration), {**journal, "running": None})
        raise
    # The step that was cut off stays noted: a half-made worktree is made again.
    save_json(_journal_file(target, migration), journal)


def _drop_locks(target: Path) -> None:
    """Remove the locks our killed git left."""
    common = target / git_text(target, "rev-parse", "--git-common-dir")
    locks = [common / name for name in ("index.lock", "HEAD.lock", "config.lock")]
    locks += [common / "packed-refs.lock", *common.glob("refs/**/*.lock")]
    locks += common.glob("worktrees/*/index.lock")
    locks += common.glob("worktrees/*/HEAD.lock")
    for lock in locks:
        lock.unlink(missing_ok=True)


class _Placing:
    def __init__(self, repo: RepoInfo, target: Path, migration: str, replaced: Path) -> None:
        self.repo, self.target, self.migration, self.replaced = repo, target, migration, replaced
        self.file = _journal_file(target, migration)
        self.journal = _journal(target, migration)
        self.interrupted = self.journal["running"]

    def name(self, words: str) -> None:
        if words not in self.journal["named"]:
            self.journal["named"].append(words)
            save_json(self.file, self.journal)

    def step(self, name: str, work: Callable[[], None], of: Checkout | None = None) -> None:
        """Run one step unless it's done. A step that fails is named, and the next one goes on.

        `of`: the checkout the step was filling, for words on how to get its work.
        """
        if name in self.journal["done"]:
            return
        self.journal["running"] = name
        save_json(self.file, self.journal)
        try:
            work()
            self.journal["done"].append(name)
        except (GitError, OSError) as error:
            refs = f"refs/fleet/{self.migration}"
            words = (
                f"{self.target}: {name} failed ({error}); the old PC's commits and loose files are "
                f"kept under {refs}/ (`git -C {shell_quoted(str(self.target))} "
                f'for-each-ref "{refs}"` lists them)'
            )
            if of:
                words = f"{words}. {where_work_is(self.target, of, self.migration)}"
            self.name(words)
        self.journal["running"] = None
        save_json(self.file, self.journal)

    def exclude(self) -> None:
        file = git_path(self.target, "info/exclude")
        have = file.read_bytes() if file.is_file() else b""
        lines = {line.rstrip(b"\r") for line in have.split(b"\n")}
        wanted = self.repo.exclude.encode("utf-8", "surrogateescape").split(b"\n")
        new = [line.rstrip(b"\r") for line in wanted if line.rstrip(b"\r") not in lines]
        if not new:
            return
        file.parent.mkdir(parents=True, exist_ok=True)
        gap = b"" if not have or have.endswith(b"\n") else b"\n"
        file.write_bytes(have + gap + b"\n".join(new) + b"\n")

    def state(self) -> None:
        kept = self.replaced / safe_name(self.repo.part)
        for words in apply_state(self.target, self.repo.main, self.migration, kept):
            self.name(words)

    def _upstream(self, branch: Branch) -> None:
        for key, value in (("remote", branch.remote), ("merge", branch.merge)):
            setting = f"branch.{branch.name}.{key}"
            if value and not run_git(self.target, "config", "--get", setting, ok=(0, 1))[1]:
                run_git(self.target, "config", setting, value)

    def branches(self) -> None:
        for branch in self.repo.branches:
            here = commit_of(self.target, f"refs/heads/{branch.name}")
            if here is None:
                run_git(self.target, "update-ref", f"refs/heads/{branch.name}", branch.sha)
            if here in (None, branch.sha) or branch.name == self.repo.main.branch:
                self._upstream(branch)
                continue
            other = free_branch(self.target, f"from-old-pc/{branch.name}", branch.sha)
            run_git(self.target, "update-ref", f"refs/heads/{other}", branch.sha)
            self.name(f"{self.target}: {branch.name} differs here; the old PC's is {other}")

    def tags(self) -> None:
        for name, sha in self.repo.tags.items():
            ref = f"refs/tags/{name}"
            code, out = run_git(self.target, "rev-parse", "-q", "--verify", ref, ok=(0, 1))
            if code == 1:
                run_git(self.target, "update-ref", ref, sha)
            elif out.decode("ascii").strip() != sha:
                run_git(self.target, "update-ref", f"refs/tags/from-old-pc/{name}", sha)
                self.name(
                    f"{self.target}: the tag {name} differs; the old PC's is from-old-pc/{name}"
                )

    def stashes(self) -> None:
        here = set()
        if commit_of(self.target, "refs/stash"):
            here = {
                line.strip()
                for line in git_names(self.target, "stash", "list", "-z", "--format=%H")
            }
        for stash in reversed(self.repo.stashes):
            if stash.sha not in here:
                run_git(self.target, "stash", "store", "-m", stash.message, stash.sha)

    def remotes(self) -> None:
        here = git_text(self.target, "remote").split("\n")
        for remote in self.repo.remotes:
            if remote.name not in here:
                run_git(self.target, "remote", "add", remote.name, remote.url)

    def worktree(self, wanted: Checkout) -> None:
        path = Path(wanted.path)
        step = f"worktree {wanted.path}"
        linked = [os.path.normcase(p) for group in worktrees(self.target) for p in group]
        ours = self.interrupted == step
        if step not in self.journal["done"] and not ours:
            taken = os.path.lexists(path) and (not path.is_dir() or any(path.iterdir()))
            if taken or os.path.normcase(path) in linked:
                self.name(
                    f"{path} is already there and is left as it is; {wanted.branch or 'its'} work "
                    f"from the old PC isn't in it. "
                    f"{where_work_is(self.target, wanted, self.migration)}"
                )
                return
        self.step(step, lambda: self._add_worktree(wanted, path, ours), wanted)

    def _add_worktree(self, wanted: Checkout, path: Path, again: bool) -> None:
        if wanted.head is None:
            raise GitError("it has no commit yet, so copy its files by hand")
        if again:
            # Half made by our own killed run: nothing in it but what git put there.
            run_git(self.target, "worktree", "remove", "--force", "--force", str(path), ok=(0, 128))
            shutil.rmtree(path, ignore_errors=True)
            run_git(self.target, "worktree", "prune")
        run_git(self.target, "worktree", "add", "-q", "--detach", "--no-checkout", str(path),
                wanted.head)  # fmt: skip
        branch = wanted.branch
        if branch and commit_of(self.target, f"refs/heads/{branch}") != wanted.head:
            self.name(f"{path}: {branch} differs here, so the worktree is at the old PC's commit")
            wanted = Checkout(wanted.path, None, wanted.head, wanted.dirty, wanted.had_staged)
        kept = self.replaced / safe_name(f"worktree:{path}")
        for words in apply_state(path, wanted, self.migration, kept):
            self.name(words)


def place_repo(
    repo: RepoInfo,
    target: Path,
    migration: str,
    *,
    bundle: Path,
    replaced: Path,
    old: str = "the old PC",
) -> list[str]:
    """Place the repository at `target`; returns the lines to name. Repeatable.

    Args:
        repo: As `prepare` saved it, with this PC's paths.
        replaced: Where files of this PC that are written over are copied to.
        old: The old PC's name.

    Raises:
        GitError: a new repository couldn't be made.
        OSError: the journal can't be written.
    """
    check_repo(repo)
    if not (target / ".git" / "HEAD").is_file() and not (target / ".git").is_file():
        target.mkdir(parents=True, exist_ok=True)
        run_git(target, "init", "-q", "-b", repo.main.branch or "main")
    every = ["exclude", "state", "branches", "tags", "stashes", "remotes"]
    every += [f"worktree {w.path}" for w in repo.worktrees]
    journal = _journal(target, migration)
    if set(every) <= set(journal["done"]):
        return list(journal["named"])
    try:
        _fetch(target, bundle, migration)
    except GitError as error:
        return [
            f"{target}: the old PC's commits couldn't be read ({error}); it's left as it was. "
            f"The work is still on {old}"
        ]
    placing = _Placing(repo, target, migration, replaced)
    placing.step("exclude", placing.exclude)
    placing.step("state", placing.state, repo.main)
    placing.step("branches", placing.branches)
    placing.step("tags", placing.tags)
    placing.step("stashes", placing.stashes)
    placing.step("remotes", placing.remotes)
    for wanted in repo.worktrees:
        placing.worktree(wanted)
    if not placing.journal["named"]:
        placing.step("temporary refs", lambda: drop_temp_refs(target, migration))
    return list(placing.journal["named"])
