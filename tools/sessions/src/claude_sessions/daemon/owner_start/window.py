"""The owner's Allow/Deny window for owner_start, telling its endings apart.

It runs the same child as signal_confirm.confirm_async, which answers only yes or
no. Nothing in Signal answers this window for the owner: not the approval router,
and not full auto.
"""

import logging
import time
from enum import StrEnum

from signal_confirm.launcher import (
    CHILD_COMMAND,
    CHILD_START_GRACE_S,
    DEFAULT_ARM_DELAY_S,
    run_child_output_async,
)
from signal_confirm.protocol import ALLOW_TOKEN, DENY_TOKEN, DialogRequest

logger = logging.getLogger(__name__)

ANSWER_TIMEOUT_S = 300.0
_STDERR_LOG_CHARS = 2000


class Answer(StrEnum):
    """How the window ended."""

    ALLOW = "allow"
    DENIED = "denied"  # Deny, Escape or the window closed
    NO_ANSWER = "no_answer"  # The window timed out
    NO_WINDOW = "no_window"  # It couldn't start, crashed or hung


async def ask_owner(title: str, message: str) -> Answer:
    """Show the window and wait for the owner.

    Args:
        title: The window's title.
        message: Its whole text.

    Returns:
        ALLOW only for a clean exit that printed the allow token. Cancelling the
        caller closes the window.
    """
    request = DialogRequest(title, message, ANSWER_TIMEOUT_S, DEFAULT_ARM_DELAY_S)
    started = time.monotonic()
    output = await run_child_output_async(
        CHILD_COMMAND, request.to_json(), ANSWER_TIMEOUT_S + CHILD_START_GRACE_S
    )
    if output is None:
        return Answer.NO_WINDOW
    code, stdout, stderr = output
    word = stdout.strip()
    if code == 0 and word == ALLOW_TOKEN.encode():
        return Answer.ALLOW
    if code == 0 and word == DENY_TOKEN.encode():
        # The child prints "deny" for its own timeout too.
        timed_out = time.monotonic() - started >= ANSWER_TIMEOUT_S
        return Answer.NO_ANSWER if timed_out else Answer.DENIED
    logger.error(
        "The confirm window failed (exit %s): %s",
        code,
        stderr.decode(errors="replace")[-_STDERR_LOG_CHARS:],
    )
    return Answer.NO_WINDOW
