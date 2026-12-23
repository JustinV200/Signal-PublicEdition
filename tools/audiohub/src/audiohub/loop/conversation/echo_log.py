"""How the conversation describes echoes and echo-tail timing in its log and status line.

Every transcript dropped as an echo of Claude's own speech is logged with
what it matched and when it began, to tune `audio.reply_after_s`.
"""

from ..status import format_duration, quote
from .routing import Echo

# Longest part of Claude's speech quoted when an echo is dropped (its end is kept).
ECHO_QUOTE_CHARS = 60


def describe_echo(echo: Echo) -> tuple[str, str]:
    """What a dropped echo matched and when it began, for the log and status line.

    Returns:
        The quoted end of Claude's text it matched, and its timing, e.g.
        ('"...should I do it?"', "began 400 ms after Claude's audio ended").
    """
    said = quote(echo.compared_with, ECHO_QUOTE_CHARS, keep_end=True)
    return said, describe_timing(echo.started_after_audio_s)


def describe_timing(offset_s: float | None) -> str:
    """When an utterance began, given its offset from the end of Claude's audio (None: during it).

    Returns:
        E.g. "began 400 ms after Claude's audio ended".
    """
    if offset_s is None:
        return "began while Claude was still playing"
    side = "after" if offset_s >= 0 else "before"
    return f"began {format_duration(abs(offset_s))} {side} Claude's audio ended"
