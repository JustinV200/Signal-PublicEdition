"""sync_life: commits the main checkout's pending life/ changes as one `life: sync` commit.

life/ is edited live in the main checkout, so without this its notes sit
uncommitted and a landing that touches them is refused by git. Explicit paths
only: other staged or modified files are never swept in. Never pushes (life
notes ride along with the next push, refdocs/agents/managing.md).
"""

import os
import time
from dataclasses import dataclass, field
from pathlib import Path

from claude_sessions.repos.life_sync.rules import skip_reason
from claude_sessions.repos.life_sync.status import pending_life_paths
from claude_sessions.repos.worktrees import WorktreeError, default_branch, git_result, run_git

SYNC_SUBJECT = "life: sync {stamp}"
SYNC_BODY = (
    "Automatic commit of {count} life/ file(s) edited live in the main checkout, so "
    "manager worktrees and landings see current notes."
)
STAMP_FORMAT = "%Y-%m-%d %H:%M"
SYNCED, NOTHING, SKIPPED, FAILED = "synced", "nothing", "skipped", "failed"
# Files whose presence means the repo is mid-operation and a commit would land in the wrong place.
BUSY_MARKERS = ("MERGE_HEAD", "rebase-merge", "rebase-apply", "CHERRY_PICK_HEAD", "REVERT_HEAD")
PATHSPEC_ARGS = ("--pathspec-from-file=-", "--pathspec-file-nul")


@dataclass(frozen=True)
class LifeSyncResult:
    """What a sync did.

    Attributes:
        status: SYNCED, NOTHING, SKIPPED (the repo isn't in a state to commit) or FAILED.
        reason: One line saying why.
        commit: The short hash when SYNCED.
        paths: What was committed (or would be, in a dry run).
        skipped: Path to the reason it was left alone.
    """

    status: str
    reason: str
    commit: str | None = None
    paths: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)


def _blocked(repo: Path) -> str | None:
    """Why the repo can't take a commit right now (detached HEAD, mid-rebase...), or None."""
    branch = git_result(repo, "symbolic-ref", "--short", "-q", "HEAD")
    if branch.returncode != 0:
        return "HEAD is detached"
    try:
        target = default_branch(repo)
    except WorktreeError as error:
        return str(error)
    # A life commit on a side branch would never reach the default branch by landing.
    if branch.stdout.strip() != target:
        return f"not on {target}"
    for marker in BUSY_MARKERS:
        marker_path = Path(run_git(repo, "rev-parse", "--git-path", marker))
        if not marker_path.is_absolute():
            marker_path = repo / marker_path
        if marker_path.exists():
            return f"a {marker} is in progress"
    return None


def _split_pending(repo: Path, now: float) -> tuple[list[str], dict[str, str]]:
    """Pending life/ paths split into (kept, path -> skip reason)."""
    kept: list[str] = []
    skipped: dict[str, str] = {}
    for pending in pending_life_paths(repo):
        size = modified = None
        if not pending.is_deleted:
            try:
                info = os.stat(repo / pending.path)
            except OSError:
                info = None  # Vanished since git looked; treat it like a deletion.
            if info is not None:
                size, modified = info.st_size, info.st_mtime
        reason = skip_reason(pending.path, size, modified, now)
        if reason is None:
            kept.append(pending.path)
        else:
            skipped[pending.path] = reason
    return sorted(kept), skipped


def _commit(repo: Path, kept: list[str], subject: str) -> LifeSyncResult | None:
    """Stage and commit exactly `kept`; a FAILED result (after unstaging), or None on success."""
    # Paths go through stdin (the first sync has ~400, past Windows' command-line limit) and
    # ":(literal)" so a name with [ or * isn't read as a glob.
    stdin = "\0".join(f":(literal){path}" for path in kept)
    body = SYNC_BODY.format(count=len(kept))
    added = git_result(repo, "add", *PATHSPEC_ARGS, stdin=stdin)
    if added.returncode == 0:
        done = git_result(
            repo, "commit", "-q", "-m", subject, "-m", body, *PATHSPEC_ARGS, stdin=stdin
        )
        if done.returncode == 0:
            return None
        added = done
    # Unstage only what we staged; anything else someone staged stays staged.
    git_result(repo, "reset", "-q", *PATHSPEC_ARGS, stdin=stdin)
    return LifeSyncResult(FAILED, added.stderr.strip() or added.stdout.strip())


def sync_life(
    repo: Path, *, message: str | None = None, dry_run: bool = False, now: float | None = None
) -> LifeSyncResult:
    """Commit the main checkout's pending life/ changes as one commit.

    The caller holds main_checkout_lock (a dry run writes nothing and needs no
    lock). Never pushes, never touches files outside life/, never changes the
    working tree.

    Args:
        repo: The main checkout.
        message: The commit subject (default "life: sync <date time>").
        dry_run: Only report what would be committed and skipped.
        now: The current epoch seconds (tests pass a fixed value).

    Returns:
        The result. WorktreeError from git propagates.
    """
    if not (repo / "life").is_dir():
        return LifeSyncResult(NOTHING, "no life/ folder")
    blocked = _blocked(repo)
    if blocked is not None:
        return LifeSyncResult(SKIPPED, blocked)
    kept, skipped = _split_pending(repo, time.time() if now is None else now)
    if not kept:
        return LifeSyncResult(NOTHING, "nothing to commit", skipped=skipped)
    if dry_run:
        return LifeSyncResult(NOTHING, "dry run", paths=kept, skipped=skipped)
    subject = message or SYNC_SUBJECT.format(stamp=time.strftime(STAMP_FORMAT))
    failure = _commit(repo, kept, subject)
    if failure is not None:
        return LifeSyncResult(FAILED, failure.reason, skipped=skipped)
    short = run_git(repo, "rev-parse", "--short", "HEAD")
    return LifeSyncResult(SYNCED, f"committed {len(kept)} file(s)", short, kept, skipped)
