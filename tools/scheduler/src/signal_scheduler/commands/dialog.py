"""ask_owner: the desktop Allow/Deny dialog, shown by running packages/confirm as a child.

The scheduler runs it the way it runs any other CLI and imports nothing from the package
(the tool stays standalone; k03's install step syncs packages/confirm):
`uv run --project packages/confirm --frozen --no-sync python -I -m signal_confirm` from the
repo root, with {title, message, timeout_s, arm_delay_s} as JSON on stdin and "allow" or
"deny" on stdout (signal_confirm/__main__.py). It fails closed: any other output, a
non-zero exit, a timeout or a child that can't start counts as deny.
"""

import json
import logging
import subprocess
from collections.abc import Callable

from signal_scheduler.client import NO_WINDOW
from signal_scheduler.commands.tool_clis import child_env
from signal_scheduler.paths import REPO_ROOT

log = logging.getLogger(__name__)

CONFIRM_ARGV = [
    "uv", "run", "--project", "packages/confirm", "--frozen", "--no-sync",
    "python", "-I", "-m", "signal_confirm",
]  # fmt: skip
ALLOW_TOKEN = "allow"
DIALOG_TIMEOUT_S = 120.0
ARM_DELAY_S = 1.5
# Time for uv, Python and Tk to start before the parent stops waiting.
CHILD_START_GRACE_S = 30.0

# subprocess.run's shape; tests pass a fake child.
ChildRunner = Callable[..., subprocess.CompletedProcess]
# (title, message) -> True only on Allow.
AskOwner = Callable[[str, str], bool]


def ask_owner(title: str, message: str, run: ChildRunner = subprocess.run) -> bool:
    """Show the dialog and wait for the owner's answer.

    Args:
        title: The window title.
        message: The body; "\\n" separates lines.
        run: Starts the child (tests pass a fake).

    Returns:
        True only when the child exited 0 and printed exactly "allow". Never raises.
    """
    request = {
        "title": title,
        "message": message,
        "timeout_s": DIALOG_TIMEOUT_S,
        "arm_delay_s": ARM_DELAY_S,
    }
    try:
        done = run(
            CONFIRM_ARGV,
            input=json.dumps(request),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=DIALOG_TIMEOUT_S + CHILD_START_GRACE_S,
            cwd=REPO_ROOT,
            env=child_env(),
            creationflags=NO_WINDOW,
        )
    except (subprocess.TimeoutExpired, OSError, ValueError) as error:
        log.warning("the confirm dialog didn't answer, so it counts as deny: %s", error)
        return False
    if done.returncode != 0 or done.stdout.strip() != ALLOW_TOKEN:
        log.warning("the confirm dialog said deny (exit %s)", done.returncode)
        return False
    return True
