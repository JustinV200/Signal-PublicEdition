"""Undo the last update (spec 7.5): back to the exact pre-update commit, local edits kept.

Offered only while HEAD is still where the update left it, so commits made since
are never dropped. `git reset --keep` moves to the commit of local edits (or the
pre-update commit when none was made), refusing rather than overwriting anything. When there was
a commit of local edits, a mixed reset then moves HEAD to the pre-update commit
and leaves those edits in the working tree, uncommitted, as they were before.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from signal_console.updates.gitops import SHORT_SHA_CHARS, Git
from signal_console.updates.poststeps import PostSteps
from signal_console.updates.state import UNKNOWN, load_state, update_state


class UndoRefused(RuntimeError):
    """There is nothing to undo, or the working tree has edits that undo could clobber."""


NOTHING_TO_UNDO = "There's no update to undo."
COMMITTED_SINCE = (
    "You've committed since the last update, so undoing it here could drop that work; "
    "ask Claude to undo it instead."
)


def undo_blocker(git: Git, state: dict[str, Any]) -> str | None:
    """Why the last update can't be undone, or None when it can.

    Undo is allowed only while HEAD is still the commit the update ended on, so
    commits made after it are never reset away.

    Raises:
        GitError: HEAD couldn't be read.
    """
    pre_sha, post_sha = state.get("pre_update_sha"), state.get("post_update_sha")
    if not isinstance(pre_sha, str) or not isinstance(post_sha, str):
        return NOTHING_TO_UNDO
    return None if git.head() == post_sha else COMMITTED_SINCE


def undo_update(
    git: Git, state_path: Path, post_steps: PostSteps, log: Callable[[str], None]
) -> bool:
    """Reset to before the last update and run the post-steps for what that changed.

    Args:
        git: Runs git in the checkout.
        state_path: update.json (the recorded shas; cleared on success).
        post_steps: Syncs, rebuilds and restarts what the undo changed.
        log: Takes each progress line for the user.

    Returns:
        True when every post-step worked.

    Raises:
        UndoRefused: Nothing to undo, commits made since the update, or uncommitted edits.
        GitError: A reset failed.
    """
    state = load_state(state_path)
    blocker = undo_blocker(git, state)
    if blocker is not None:
        raise UndoRefused(blocker)
    if git.is_dirty():
        raise UndoRefused(
            "You have uncommitted edits; commit them (or ask Claude to) before undoing."
        )
    pre_sha, local_sha = state["pre_update_sha"], state["local_commit_sha"]
    old_head = git.head()
    log("Going back to before the last update...")
    target = local_sha or pre_sha
    git.out("reset", "-q", "--keep", target)
    if local_sha:
        git.out("reset", "-q", "--mixed", pre_sha)
    # From the commit of local edits, so the post-steps see only what the update changed.
    is_ok = post_steps.run(git.changed_paths(target, old_head), log)
    result = f"Undid the last update; back on {pre_sha[:SHORT_SHA_CHARS]}."
    update_state(
        state_path,
        pre_update_sha=None,
        local_commit_sha=None,
        post_update_sha=None,
        state=UNKNOWN,
        message="Check again to see the update.",
        last_result=result,
    )
    log(result)
    return is_ok
