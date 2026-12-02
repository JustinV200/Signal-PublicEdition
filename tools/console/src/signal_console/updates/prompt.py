"""The Hand to Claude prompt for an update that clashes with the user's edits (spec 7.4).

The console only builds the text; the page sends it to the linked Claude session
or copies it. Nothing on disk changes here.
"""

from typing import Any

from signal_console.updates.check import (
    UPSTREAM_BRANCH,
    UPSTREAM_REF,
    UPSTREAM_REMOTE,
    UPSTREAM_URL,
)


def build_prompt(state: dict[str, Any], head_sha: str | None) -> str:
    """The merge request for Claude.

    Args:
        state: The update state (its conflicts and any recorded pre-update sha).
        head_sha: The checkout's HEAD now, the sha to return to if the merge goes wrong.
            Never the recorded pre-update sha: after an aborted update HEAD is the commit
            of local edits, and resetting before it would drop them.
    """
    conflicts = state.get("conflicts") or []
    clash_lines = "\n".join(f"- {path}" for path in conflicts) or "- (none found yet; check again)"
    undo_sha = head_sha or "the current HEAD"
    return (
        "Please update this Signal checkout with the latest public edition.\n\n"
        f"1. Run `git fetch {UPSTREAM_REMOTE} {UPSTREAM_BRANCH}` (the `{UPSTREAM_REMOTE}` "
        f"remote is {UPSTREAM_URL}; add it if it's missing).\n"
        "2. If there are uncommitted edits, commit them first so nothing is lost.\n"
        f"3. Merge `{UPSTREAM_REF}` into `{UPSTREAM_BRANCH}`. Resolve each conflict keeping "
        "my customisations while taking upstream's new features.\n"
        "4. Run the tests of the tools the merge changed.\n"
        "5. Tell me what changed and what of mine you kept.\n\n"
        f"Files that clash:\n{clash_lines}\n\n"
        f"Before you start, HEAD is {undo_sha}; `git reset --keep {undo_sha}` gets back there."
    )
