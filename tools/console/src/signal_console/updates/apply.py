"""Apply a checked, clean update (spec 7.3): save local edits, merge upstream, run post-steps.

The caller (service.py) has just re-run the check and seen `available`. The
pre-update HEAD goes into the state file before anything changes, so Undo can
always get back to it. An unexpected conflict aborts the merge and leaves the
checkout as it was apart from the commit of local edits (which Undo also reverts).
"""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from signal_console.updates.check import UPSTREAM_REF
from signal_console.updates.gitops import SHORT_SHA_CHARS, Git, GitError
from signal_console.updates.poststeps import PostSteps
from signal_console.updates.state import (
    ERROR,
    NEEDS_CLAUDE,
    UP_TO_DATE,
    load_state,
    update_state,
)

LOCAL_COMMIT_MESSAGE = "Local changes before update {stamp}"


def apply_update(
    git: Git, state_path: Path, post_steps: PostSteps, log: Callable[[str], None]
) -> bool:
    """Merge upstream/main into the checkout and run the post-steps.

    Args:
        git: Runs git in the checkout.
        state_path: update.json (pre-update sha, local commit, result).
        post_steps: Syncs, rebuilds and restarts what the update changed.
        log: Takes each progress line for the user.

    Returns:
        True when the update and every post-step worked.

    Raises:
        GitError: A git step other than the merge failed (e.g. the commit of local edits).
    """
    behind = load_state(state_path)["behind"]
    pre_sha = git.head()
    update_state(state_path, pre_update_sha=pre_sha, local_commit_sha=None, post_update_sha=None)
    identity = git.identity_flags()
    if git.is_dirty():
        log("Saving your edits in a commit first...")
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        git.out("add", "-A")
        git.out(*identity, "commit", "-q", "-m", LOCAL_COMMIT_MESSAGE.format(stamp=stamp))
        update_state(state_path, local_commit_sha=git.head())
    log(f"Merging {behind} new commit(s)...")
    merge = git.run(*identity, "merge", "--no-edit", UPSTREAM_REF)
    if merge.returncode != 0:
        for line in (merge.stdout + merge.stderr).strip().splitlines():
            log(line)
        _handle_failed_merge(git, state_path, pre_sha, log)
        return False
    head = git.head()
    update_state(state_path, post_update_sha=head)
    is_ok = post_steps.run(git.changed_paths(pre_sha, head), log)
    result = f"Updated to {head[:SHORT_SHA_CHARS]} ({behind} commits)."
    if not is_ok:
        result += " A step after the update failed (see above); Undo or Hand to Claude can help."
    update_state(
        state_path, state=UP_TO_DATE, behind=0, conflicts=[], message=result, last_result=result
    )
    log(result)
    return is_ok


def _handle_failed_merge(
    git: Git, state_path: Path, pre_sha: str, log: Callable[[str], None]
) -> None:
    """Back out of a failed merge: a conflict goes to Claude, anything else is an error.

    Raises:
        GitError: `git merge --abort` failed, so a merge is still in progress.
    """
    conflicts = git.out_or_empty("diff", "--name-only", "--diff-filter=U").splitlines()
    is_merging = git.succeeds("rev-parse", "-q", "--verify", "MERGE_HEAD")
    if conflicts or is_merging:
        abort = git.run("merge", "--abort")
        if abort.returncode != 0:
            raise GitError(f"git merge --abort failed: {abort.stderr.strip()}")
        state = NEEDS_CLAUDE
        message = "The update clashed with your edits after all; Claude can merge it."
    else:
        state, conflicts = ERROR, []
        message = "The merge failed (see above); nothing was merged."
    head = git.head()
    # Only the commit of local edits is left to undo; with none, there's nothing to undo.
    undo_point = {"post_update_sha": head} if head != pre_sha else {"pre_update_sha": None}
    update_state(
        state_path,
        state=state,
        conflicts=conflicts,
        message=message,
        last_result=message,
        **undo_point,
    )
    log(message)
