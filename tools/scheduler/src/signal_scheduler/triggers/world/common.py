"""Shared pieces of the outside event triggers: the check interval, change memory, and
reading another tool's output.

Every outside trigger is polled (no tool publishes a feed for these in M2), at the item's
`every_minutes` and never more often than the minimum interval (5 minutes by default).
A poller remembers what it saw last, so the same mail, text or PR state counts once, and
its first check is a baseline: what was already there when the item was saved never fires.
The interval field and its rule are the shared ones in triggers/checked.py.
"""

import json

from signal_scheduler.checks import CheckContext, Errors, check_known_keys
from signal_scheduler.client import ToolResult
from signal_scheduler.triggers.checked import EVERY_FIELD, check_every

# Seen ids kept per item: well past one search page, so an old id can't come back as new.
MAX_SEEN_IDS = 500
MAX_ERROR_CHARS = 200


class WorldError(RuntimeError):
    """An outside check failed or was refused; the message says why in words."""


def check_spec(spec: dict, fields: set[str], ctx: CheckContext) -> Errors:
    """Unknown keys and the check interval, the part every outside trigger shares.

    Args:
        spec: The trigger.
        fields: The kind's own fields (besides "kind" and "every_minutes").
        ctx: Holds the minimum interval.
    """
    errors = check_known_keys(spec, fields | {"kind", EVERY_FIELD})
    errors.update(check_every(spec, ctx))
    return errors


def track_new_ids(found: list[str], memory: dict | None) -> tuple[list[str], dict]:
    """The ids in `found` not seen before, and the memory to keep.

    A first check (memory None) is a baseline: it remembers everything and returns none.
    """
    seen = [] if memory is None else list(memory.get("seen", []))
    fresh = [] if memory is None else [item for item in found if item not in seen]
    kept = list(dict.fromkeys([*found, *seen]))[:MAX_SEEN_IDS]
    return fresh, {"seen": kept}


def track_state(state: object, memory: dict | None) -> tuple[bool, dict]:
    """Whether `state` differs from the last one seen, and the memory to keep.

    A first check (memory None) is a baseline and never counts as a change.
    """
    has_changed = memory is not None and memory.get("state") != state
    return has_changed, {"state": state}


def parse_json_output(result: ToolResult, what: str) -> object:
    """A CLI's stdout as JSON.

    Raises:
        WorldError: It exited non-zero or printed something other than JSON.
    """
    if not result.is_ok:
        raise WorldError(f"{what} failed: {last_line(result.stderr)}")
    try:
        return json.loads(result.stdout)
    except ValueError as error:
        raise WorldError(f"{what} didn't print JSON") from error


def framed_json(result: ToolResult, tag: str, what: str) -> object:
    """The JSON inside `<tag>...</tag>` in a CLI's stdout (rcs frames what it prints).

    The framer escapes every `<` inside, so the first closing tag is the real end.

    Raises:
        WorldError: It failed, or the frame is missing or isn't JSON.
    """
    if not result.is_ok:
        raise WorldError(f"{what} failed: {last_line(result.stderr)}")
    opener, closer = f"<{tag}>", f"</{tag}>"
    start = result.stdout.find(opener)
    end = result.stdout.find(closer, start + len(opener))
    if start < 0 or end < 0:
        raise WorldError(f"{what} printed no {tag} frame")
    try:
        return json.loads(result.stdout[start + len(opener) : end])
    except ValueError as error:
        raise WorldError(f"{what} printed a frame that isn't JSON") from error


def last_line(text: str) -> str:
    """A CLI's last stderr line, capped (it goes to the run history)."""
    lines = [line.strip() for line in text.strip().splitlines() if line.strip()]
    return (lines[-1] if lines else "no reason given")[:MAX_ERROR_CHARS]
