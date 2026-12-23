"""Parent side of the choose dialog: runs it in a short-lived child process and reads the answer.

choose_async() awaits the child without blocking the event loop. It fails
closed to "skipped" (None): bad arguments, a child that can't start, crashes,
hangs past its deadline or prints anything but a valid answer all skip and log
why. The answer is checked against the request, so the caller only ever gets
one of its own option strings or the typed Other text, sanitized.
"""

import json
import logging
import sys
from collections.abc import Sequence

from signal_confirm.launcher import (
    CHILD_START_GRACE_S,
    DEFAULT_ARM_DELAY_S,
    STDERR_LOG_CHARS,
    run_child_output_async,
)
from signal_confirm.protocol import MAX_OTHER_CHARS, OPTION_KEY, OTHER_KEY, ChooseRequest
from signal_confirm.sanitize import sanitize_text

# A skipped question shouldn't hold an agent for long by default.
DEFAULT_CHOOSE_TIMEOUT_S = 900.0
CHOOSE_COMMAND = (sys.executable, "-I", "-m", "signal_confirm.choose_dialog")

logger = logging.getLogger(__name__)


async def choose_async(
    title: str,
    question: str,
    options: Sequence[str],
    *,
    recommended: str | None = None,
    allow_other: bool = True,
    timeout_s: float = DEFAULT_CHOOSE_TIMEOUT_S,
    arm_delay_s: float = DEFAULT_ARM_DELAY_S,
) -> str | None:
    """Ask the owner one question and await their pick.

    Cancelling the awaiting task closes the dialog (the child is killed).

    Args:
        title: Window title (sanitized before display).
        question: The question; "\\n" separates lines (each line is sanitized).
        options: The option labels (1 to protocol.MAX_OPTIONS; sanitized for display).
        recommended: The option to label "(Recommended)", or None.
        allow_other: Whether to offer a field for a typed answer.
        timeout_s: Seconds before the dialog closes as skipped.
        arm_delay_s: Seconds the answer buttons stay disabled after the window appears.

    Returns:
        The chosen option exactly as passed in, the typed Other text (sanitized,
        at most MAX_OTHER_CHARS), or None when skipped. Never raises.
    """
    try:
        request = ChooseRequest(
            title, question, tuple(options), recommended, allow_other, timeout_s, arm_delay_s
        )
    except (TypeError, ValueError):
        logger.exception("Invalid choose request; skipping without a dialog")
        return None
    output = await run_child_output_async(
        CHOOSE_COMMAND, request.to_json(), timeout_s + CHILD_START_GRACE_S
    )
    return None if output is None else read_choice(request, *output)


def read_choice(
    request: ChooseRequest, returncode: int | None, stdout: bytes, stderr: bytes
) -> str | None:
    """Turn the child's exit code and output into the owner's answer.

    Args:
        request: What the dialog was asked, to check the answer against.
        returncode: The child's exit code.
        stdout: Its output: one JSON object (see protocol.py).
        stderr: Its error output, logged on failure.

    Returns:
        One of request.options, the Other text (only when allowed and not blank),
        or None for skipped and for anything unexpected.
    """
    if returncode != 0:
        error_text = stderr.decode(errors="replace")[-STDERR_LOG_CHARS:]
        logger.error("Choose dialog failed (exit %s); skipping. %s", returncode, error_text)
        return None
    try:
        answer = json.loads(stdout)
    except ValueError:
        answer = None
    if not isinstance(answer, dict):
        logger.error("Choose dialog printed an unexpected answer %r; skipping", stdout[:100])
        return None
    return _checked(request, answer)


def _checked(request: ChooseRequest, answer: dict[str, object]) -> str | None:
    """A listed option by index, or the sanitized Other text; None for anything else."""
    index = answer.get(OPTION_KEY)
    # bool is an int subclass; True isn't an index.
    if isinstance(index, int) and not isinstance(index, bool):
        return request.options[index] if 0 <= index < len(request.options) else None
    other = answer.get(OTHER_KEY)
    if request.allow_other and isinstance(other, str):
        return sanitize_text(other, MAX_OTHER_CHARS) or None
    return None
