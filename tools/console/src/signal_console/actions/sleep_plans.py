"""The sleep mode button's step and its wake-time check (plans.py builds the plan from them).

The wake time is the only free text from the page that reaches a command, so it is checked
here against what sleepmode itself reads, and passed on as one `--wake=<text>` argv item.
"""

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from signal_console.actions.errors import ActionError

MAX_WAKE_CHARS = 40
# Copied from tools/sleepmode/src/sleepmode/schedule/wake_time.py (tools stay standalone):
# keep in step. "7", "07:00", "7:30", "7am", "7:30 p.m." (case-insensitive).
_CLOCK_TIME = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*(?:([ap])\.?\s*m\.?)?\s*$", re.IGNORECASE)
BAD_WAKE_TIME = "not a time sleepmode reads: use 07:00, 7am or an ISO date-time"


@dataclass(frozen=True)
class SleepStep:
    """One `sleepmode ...` CLI command.

    Attributes:
        args: The arguments after `sleepmode` (fixed, apart from a checked `--wake=<time>`).
        done_text: What the console says when it worked.
    """

    args: tuple[str, ...]
    done_text: str


def wake_text(value: Any) -> str | None:
    """The stripped wake time to pass to `sleepmode sleep`, or None for no wake time.

    Raises:
        ActionError: Not a string of at most MAX_WAKE_CHARS that sleepmode reads.
    """
    if value is None:
        return None
    if not isinstance(value, str) or len(value) > MAX_WAKE_CHARS:
        raise ActionError(BAD_WAKE_TIME)
    text = value.strip()
    if not text:
        return None
    if _CLOCK_TIME.match(text) is None and not _is_iso(text):
        raise ActionError(BAD_WAKE_TIME)
    return text


def _is_iso(text: str) -> bool:
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True
