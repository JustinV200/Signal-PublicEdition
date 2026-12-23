"""Step 1 of `fleet migrate`: what must be so on a PC before anything is touched."""

from signal_fleet.cli.context import Context
from signal_fleet.errors import Refused
from signal_fleet.gitwork import GitError, git_path, git_text, is_ancestor, run_git

_UNDER_WAY = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply")


def head_of(ctx: Context) -> str:
    """This checkout's commit."""
    return git_text(ctx.paths.repo_root, "rev-parse", "HEAD")


def check_branch(ctx: Context) -> None:
    """
    Raises:
        Refused: a merge or rebase is half done, or this isn't the default branch.
    """
    root = ctx.paths.repo_root
    if any(git_path(root, name).exists() for name in _UNDER_WAY):
        raise Refused(f"a merge or rebase is half done in {root}: finish or abort it first")
    code, out = run_git(
        root, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", ok=(0, 1)
    )
    default = out.decode("utf-8", "replace").strip().partition("/")[2] if code == 0 else "main"
    current = run_git(root, "symbolic-ref", "-q", "--short", "HEAD", ok=(0, 1))[1]
    if current.decode("utf-8", "replace").strip() != default:
        raise Refused(f"switch {root} to the branch `{default}` first (`git switch {default}`)")


def check_unchanged(ctx: Context, here: str) -> None:
    """The new PC's checkout, before it is overwritten.

    Raises:
        Refused: tracked files have changes.
    """
    root = ctx.paths.repo_root
    if run_git(root, "status", "--porcelain", "--untracked-files=no")[1].strip():
        raise Refused(
            f"{root} on {here} has changed files: run `git stash -u` in {root}, then run this again"
        )


def check_versions(ctx: Context, new_head: str, old: str, new: str) -> None:
    """The new PC's commit must be this one's or an earlier one.

    Raises:
        Refused: it has commits this PC doesn't.
    """
    root = ctx.paths.repo_root
    try:
        if is_ancestor(root, new_head, head_of(ctx)):
            return
    except GitError:
        pass  # a commit this PC has never seen
    raise Refused(
        f"{new} has Signal commits that {old} doesn't. Push them on {new} and run `git pull` "
        f"here on {old}, then run this again"
    )
