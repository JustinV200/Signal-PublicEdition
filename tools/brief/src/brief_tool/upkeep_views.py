"""What `brief stale` and `brief tidy` say, shared by the CLI and the MCP tools.

Stale titles can hold outside text, so a model-bound answer frames them
(signal_untrusted) under one trusted line, like every other brief output.
"""

from datetime import datetime

from signal_brief import (
    BRIEF_TAG,
    ERROR_QUOTE_CHARS,
    BriefPaths,
    Entry,
    close_entries,
    compose,
    mark_stale,
    stale_after,
)
from signal_untrusted import framed

from brief_tool.wording import NO_STALE, STALE_LINE

MAX_STALE_LISTED = 100
TIDY_ACTIONS = ("stale", "superseded", "duplicate")


def stale_data(stale: tuple[Entry, ...]) -> dict[str, object]:
    """The stale waits as frame data: up to MAX_STALE_LISTED refs, titles and dates."""
    listed = [
        {"ref": e.ref, "title": e.content.title, "logged": e.at.date().isoformat()}
        for e in stale[:MAX_STALE_LISTED]
    ]
    data: dict[str, object] = {"stale": listed}
    if len(stale) > MAX_STALE_LISTED:
        data["more"] = len(stale) - MAX_STALE_LISTED
    return data


def stale_framed(paths: BriefPaths, now: datetime) -> str:
    """The stale list as one trusted line plus one frame, or NO_STALE."""
    stale = compose(paths, now=now).stale
    if not stale:
        return NO_STALE
    return framed(STALE_LINE.format(days=stale_after(paths).days), stale_data(stale), BRIEF_TAG)


def stale_text(paths: BriefPaths, now: datetime) -> str:
    """The stale list as markdown for the owner, or NO_STALE."""
    stale = compose(paths, now=now).stale
    if not stale:
        return NO_STALE
    days = stale_after(paths).days
    lines = [f"# Stale waits (untouched {days}+ days; not counted)"]
    lines += [f"- {e.ref} {e.content.title} (logged {e.at.date().isoformat()})" for e in stale]
    return "\n".join(lines)


def tidy(paths: BriefPaths, action: str, refs: list[str], now: datetime) -> str:
    """Mark refs stale or close them (superseded or duplicate); the line says what happened.

    Raises:
        ValueError: `action` isn't one of TIDY_ACTIONS.
        BriefLogError: The lock timed out, or the log couldn't be written.
    """
    if action not in TIDY_ACTIONS:
        raise ValueError(f"action must be one of {', '.join(TIDY_ACTIONS)}")
    if action == "stale":
        result, verb = mark_stale(paths, refs, now), "Marked"
    else:
        result, verb = close_entries(paths, refs, action, now), "Closed"
    done = ", ".join(entry.ref for entry in result.changed)
    line = f"{verb} {len(result.changed)} ({result.op}): {done}." if done else f"{verb} 0."
    if result.skipped:
        line += f"\nSkipped: {', '.join(ref[:ERROR_QUOTE_CHARS] for ref in result.skipped)}."
    return line
