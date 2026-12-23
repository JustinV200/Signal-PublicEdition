"""What the owner's brief hears from the runners: blocked new tools and failure streaks.

A spoken alert is easy to miss, so these also go to the brief (tools/brief) as
heads-ups, through its own CLI as a hidden child process. `brief log` has no key to
update an entry by, so a blocked tool is remembered in the state file's announced
keys and logged once (until the key expires, ANNOUNCED_KEEP_S).
"""

import logging
import re
from collections.abc import Callable

from mail_digest.child_env import run_hidden
from mail_digest.memory import DigestState, remember_announced
from mail_digest.settings import BRIEF_PROJECT, BRIEF_TIMEOUT_S, NOTIFY_SOURCE
from mail_digest.steps.outcome import RETENTION

log = logging.getLogger(__name__)

# How many failed digest runs in a row make a heads-up.
FAILURE_STREAK = 3
# signal_brief's limits on an entry (packages/brief, log/validate.py).
MAX_TITLE_CHARS = 140
MAX_DETAIL_CHARS = 600


def log_heads_up(
    title: str,
    detail: str,
    source: str = NOTIFY_SOURCE,
    run: Callable[[str, list[str], int], bool] = run_hidden,
    untrusted: bool = False,
) -> bool:
    """Add one heads_up entry to the brief. True once it's logged.

    Line breaks are flattened and both texts are cut to the brief's limits. source
    says who logged it. untrusted is for text with words from the mail in it: the brief
    then shows the entry as coming from outside. A CLI that fails or times out is
    logged and False, never raised.
    """
    title = " ".join(title.split())[:MAX_TITLE_CHARS]
    detail = " ".join(detail.split())[:MAX_DETAIL_CHARS]
    argv = [
        "uv", "run", "--project", str(BRIEF_PROJECT), "--frozen", "--no-sync",
        "brief", "log", "heads_up", title, f"--detail={detail}", f"--source={source}",
    ]  # fmt: skip
    if untrusted:
        argv.append("--untrusted")
    return run("brief log", argv, BRIEF_TIMEOUT_S)


def report_denied_tools(
    state: DigestState,
    tools: tuple[str, ...],
    name: str,
    now: int,
    send: Callable[[str, str], bool],
) -> DigestState:
    """One heads-up per newly blocked tool; returns state with the logged ones remembered.

    name is the runner ("mail digest", "assignment check"). send(title, detail) is
    True once the brief has it; a tool it didn't take is tried again on a later run.
    """
    logged = []
    for tool in tools:
        key = f"tool|{_slug(name)}|{_slug(tool)}"
        title = f"{name.capitalize()} met a new tool and blocked it: {tool}"
        detail = (
            "The run went on without it. Add it to the allow or deny list in "
            "tools/mail-digest's claude/lockdown.py."
        )
        if key not in state.announced and send(title, detail):
            logged.append(key)
    return remember_announced(state, logged, now, RETENTION)


def report_failure_streak(failures: int, error: str, send: Callable[[str, str], bool]) -> None:
    """A heads-up when the digest's failure count reaches FAILURE_STREAK.

    Only that exact count, so the next one is after a success and as many failures
    again. error is the runner's own error text, never anything from the mail.
    """
    if failures != FAILURE_STREAK:
        return
    title = f"The mail digest has failed {failures} times in a row"
    send(title, f"Last error: {error}. Check tools/mail-digest's log.")


def _slug(text: str) -> str:
    """text as one part of a state key (memory.state.KEY_PATTERN)."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:80]
