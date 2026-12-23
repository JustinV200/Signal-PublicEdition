"""What a caller asks `rcs notify` to send, checked and cleaned, and how merged texts read.

The text is trusted wording from the caller (DESIGN.md 10), but it's still
cleaned of control and invisible characters and capped at `notify.max_chars`.
Approval wording is refused outright (NotifyRefused), never withheld or held:
only `rcs approval ask` may write an approval prompt, so a refused text goes
nowhere, the brief included.
"""

import re
from dataclasses import dataclass

from signal_brief import PRIORITIES

from rcs_tool.owner import AGENT_MARKER, MAX_CHUNK_CHARS, clean_post, has_approval_wording
from rcs_tool.views import cap_text

URGENT = "urgent"
DEFAULT_PRIORITY = "normal"
DEFAULT_SOURCE = "agent"
# The brief's source rule (signal_brief's validate), so a held text can always be logged.
SOURCE_PATTERN = re.compile(r"^[a-z0-9_-]{1,32}$")
# One owner-channel text holds the marker, a space and this much.
TEXT_BUDGET = MAX_CHUNK_CHARS - len(AGENT_MARKER) - 1


class NotifyRefused(ValueError):
    """The text has approval wording, so it's refused (never sent, never briefed)."""


@dataclass(frozen=True)
class NotifyRequest:
    """One `rcs notify` / `rcs_notify` call, as the caller gave it.

    Attributes:
        text: The caller's words.
        priority: One of signal_brief's PRIORITIES; URGENT has its own cap and rings
            through quiet hours.
        source: Who asks, for the brief (lowercase letters, digits, - and _).
        reply: The caller answers one of the owner's texted jobs (needs a live job_id).
        job_id: The `[Signal text]` hand-off's job id.
    """

    text: str
    priority: str = DEFAULT_PRIORITY
    source: str = DEFAULT_SOURCE
    reply: bool = False
    job_id: str = ""


@dataclass(frozen=True)
class Notice:
    """A checked request: cleaned, capped text with its priority and source."""

    text: str
    priority: str
    source: str


def make_notice(request: NotifyRequest, max_chars: int) -> Notice:
    """Check and clean a request.

    Raises:
        NotifyRefused: Approval wording (checked on the raw text, whose invisible
            characters can hide a word break, and before and after the cap, since a cut
            can make a new match).
        ValueError: An unknown priority, a bad source, or no text left after cleaning.
    """
    if request.priority not in PRIORITIES:
        raise ValueError(f"priority must be one of {', '.join(PRIORITIES)}")
    if not SOURCE_PATTERN.fullmatch(request.source):
        raise ValueError("source must be 1-32 lowercase letters, digits, - or _")
    cleaned = clean_post(request.text)
    capped = cap_text(cleaned, max_chars)
    if any(has_approval_wording(text) for text in (request.text, cleaned, capped)):
        raise NotifyRefused("refused: notify texts can't look like an approval prompt")
    if not capped:
        raise ValueError("text is empty")
    return Notice(capped, request.priority, request.source)


def compose_text(texts: list[str], held: int) -> tuple[str, int]:
    """One owner-channel text for the first of `texts` that fit whole, noting the rest as held.

    Args:
        texts: Checked notice texts, in order (each at most `notify.max_chars`).
        held: Texts already held in the brief over the cap.

    Returns:
        (text, count): "a" or "3 updates:\\n- a\\n- b\\n- c", then "(N more in the brief)"
        when anything is held, and how many of `texts` it includes. The caller puts
        texts[count:] in the brief; they're counted in N. No text is cut: one always fits,
        since notify.max_chars is at most 600.
    """
    for count in range(len(texts), 1, -1):
        text = _merged(texts[:count], held + len(texts) - count)
        if len(text) <= TEXT_BUDGET:
            return text, count
    return _merged(texts[:1], held + len(texts) - 1), 1


def _merged(texts: list[str], held: int) -> str:
    """`texts` as one text ("N updates:" and a line each when several), with the held note."""
    if len(texts) == 1:
        body = texts[0]
    else:
        body = "\n".join([f"{len(texts)} updates:", *(f"- {text}" for text in texts)])
    return body + _held_note(held)


def _held_note(held: int) -> str:
    """The "(N more in the brief)" line, or "" when nothing is held."""
    return f"\n({held} more in the brief)" if held > 0 else ""
