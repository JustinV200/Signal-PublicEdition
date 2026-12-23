"""The chain trigger: another schedule finishes or fails, from the scheduler's own runs.

Shape:
  {"kind": "item_done", "item": "s-1a2b3c4d", "when": "finishes" | "fails" | "either"}
  ("when" defaults to "finishes")

The daemon posts an "item_done" event {item_id, result ("ran" | "failed"), reason, chain,
key} when a run of a saved item ends; a background command's run ends when its process
exits. A chain that would loop back to an item already in it is refused at save (when the
validator is given the stored items), and the daemon stops a running chain after
MAX_CHAIN_LINKS links, so an edit made around the check still can't run forever.
"""

import json
import re

from signal_scheduler.checks import CheckContext, Errors, check_known_keys
from signal_scheduler.triggers.checked import SUBSCRIBED
from signal_scheduler.triggers.event import Fired
from signal_scheduler.triggers.kind import TriggerKind

KIND = "item_done"
ITEM_ID_PATTERN = re.compile(r"s-[A-Za-z0-9]{1,32}")
# "when" -> the run results that fire it, and the words for them.
WHEN = {
    "finishes": ({"ran"}, "finishes"),
    "fails": ({"failed"}, "fails"),
    "either": ({"ran", "failed"}, "finishes or fails"),
}
DEFAULT_WHEN = "finishes"


def _validate(spec: dict, ctx: CheckContext) -> Errors:
    errors = check_known_keys(spec, {"kind", "item", "when"})
    if spec.get("when", DEFAULT_WHEN) not in WHEN:
        errors["when"] = f"Pick one of: {', '.join(WHEN)}."
    source = spec.get("item")
    if not isinstance(source, str) or not ITEM_ID_PATTERN.fullmatch(source):
        errors["item"] = "Pick the schedule to follow."
        return errors
    if ctx.items is None:
        return errors  # A preview or a test run: nothing stored to check against.
    if not any(item.get("id") == source for item in ctx.items):
        errors["item"] = "The schedule it follows isn't saved any more. Pick another one."
        return errors
    loop = find_loop(ctx.item_id, source, ctx.items)
    if loop:
        names = " → ".join(_name(item_id, ctx.items) for item_id in loop)
        errors["item"] = f"This chain would loop back to itself ({names})."
    return errors


def find_loop(item_id: str | None, source: str, items: tuple[dict, ...]) -> list[str] | None:
    """The loop that making `item_id` follow `source` would close, or None.

    Args:
        item_id: The item being saved (None for a new one, which nothing follows yet).
        source: The item it would follow.
        items: The stored items (the saved item's old trigger is ignored).

    Returns:
        The ids in run order, starting and ending with item_id
        (["s-a", "s-b", "s-a"]: s-a runs, then s-b, then s-a again), or None.
    """
    if item_id is None:
        return None
    # Breadth-first from item_id along "who follows whom", looking for source.
    paths = {item_id: [item_id]}
    frontier = [item_id]
    while frontier:
        current = frontier.pop(0)
        if current == source:
            return [*paths[current], item_id]
        for follower in _followers(current, item_id, items):
            if follower not in paths:
                paths[follower] = [*paths[current], follower]
                frontier.append(follower)
    return None


def _followers(source: str, saved_id: str, items: tuple[dict, ...]) -> list[str]:
    """The ids of stored items that fire when `source` runs (the saved item excluded)."""
    found = []
    for item in items:
        trigger = item.get("trigger")
        is_follower = isinstance(trigger, dict) and trigger.get("kind") == KIND
        if is_follower and trigger.get("item") == source and item.get("id") != saved_id:
            found.append(item["id"])
    return found


def _name(item_id: str, items: tuple[dict, ...]) -> str:
    for item in items:
        if item.get("id") == item_id and item.get("name"):
            return str(item["name"])
    return item_id


def _match(spec: dict, event: dict) -> Fired | None:
    if event.get("type") != KIND or event.get("item_id") != spec["item"]:
        return None
    result = event.get("result")
    if result not in WHEN[spec.get("when", DEFAULT_WHEN)][0]:
        return None
    words = "finished" if result == "ran" else "failed"
    fields = {"item": spec["item"], "result": result, "reason": event.get("reason")}
    return Fired(
        key=str(event["key"]),
        title=f"Schedule {spec['item']} {words}",
        payload=json.dumps(fields, ensure_ascii=True),
        chain=int(event.get("chain", 0)) + 1,
    )


def _describe(spec: dict) -> str:
    return f"When schedule {spec['item']} {WHEN[spec.get('when', DEFAULT_WHEN)][1]}"


def describe_named(spec: dict, items: tuple[dict, ...]) -> str:
    """The trigger's words, naming the followed schedule when it has a name.

    `When "Morning brief" finishes`; a followed item with no name keeps `_describe`'s id words.
    """
    followed = _name(spec["item"], items)
    if followed == spec["item"]:
        return _describe(spec)
    return f'When "{followed}" {WHEN[spec.get("when", DEFAULT_WHEN)][1]}'


KINDS = {
    KIND: TriggerKind(
        name=KIND,
        validate=_validate,
        describe=_describe,
        checked=lambda spec: SUBSCRIBED,
        match=_match,
    ),
}
