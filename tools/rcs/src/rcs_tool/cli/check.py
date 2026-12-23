"""The one line `rcs status --check` prints for setup's verify: words, fix and command.

setup reads a `{words, fix, command}` object from stdout's last line and treats a non-zero
exit as Down. The two pairing messages in the status report are written for an agent ("they
run `rcs pair`; you can't do it for them"), so they never reach the owner; this file words
them for the owner instead.
"""

import os

from rcs_tool.engine import MESSAGES, EngineErrorKind
from rcs_tool.service.status import DAEMON_DOWN

RUN_RCS = "uv run --project tools/rcs --frozen --no-sync rcs"
NOT_PAIRED_WORDS = "Not paired with the phone."
EXPIRED_WORDS = "The pairing has expired."
PAIR_FIX = "Pair with the phone again at the PC (stop the daemon first)."
if os.name == "nt":
    REGISTER = "powershell -NoProfile -ExecutionPolicy Bypass -File tools/rcs/register.ps1 -RunNow"
    DAEMON_FIX = "Register and start its logon task."
else:
    REGISTER = "uv run --project tools/setup --frozen --no-sync setup autostart rcs on --start"
    DAEMON_FIX = "Turn on and start its systemd unit."


def check_summary(report: dict) -> tuple[int, dict[str, str | None]]:
    """The exit code and {words, fix, command} for setup's verify.

    Args:
        report: What `status_report` returned.

    Returns:
        (1, ...) when doctor couldn't run, the phone isn't paired or the daemon is down;
        (0, ...) otherwise (a phone that is merely unreachable still passes).
    """
    message = report["message"]
    if report["paired"] is None:
        return 1, {"words": message, "fix": None, "command": None}
    if not report["paired"]:
        expired = message == MESSAGES[EngineErrorKind.NEEDS_REPAIR]
        words = EXPIRED_WORDS if expired else NOT_PAIRED_WORDS
        return 1, {"words": words, "fix": PAIR_FIX, "command": f"{RUN_RCS} pair"}
    if not report["daemon_running"]:
        return 1, {"words": DAEMON_DOWN, "fix": DAEMON_FIX, "command": REGISTER}
    return 0, {"words": message, "fix": None, "command": None}
