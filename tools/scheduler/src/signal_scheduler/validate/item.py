"""validate_item: the one validator every entry point (CLI, MCP server, console) uses.

It checks the fields a caller writes (items.EDITABLE_FIELDS) and returns field errors in
words, keyed by dotted path ("trigger.cron", "action.prompt", "limits.max_runs_per_hour").
"""

from signal_scheduler.actions import action_kind, action_kinds
from signal_scheduler.checks import CheckContext, Errors, check_int, check_known_keys, check_text
from signal_scheduler.items import EDITABLE_FIELDS, REQUIRED_FIELDS, is_owner
from signal_scheduler.triggers import trigger_kind, trigger_kinds
from signal_scheduler.validate.action_rules import check_action_rules
from signal_scheduler.validate.optional_parts import check_conditions, check_limits

MAX_NAME_CHARS = 80
MAX_COOLDOWN_MINUTES = 7 * 24 * 60


def validate_item(item: object, ctx: CheckContext) -> Errors:
    """Check an item's editable fields.

    Args:
        item: The item as the caller sent it (parsed JSON).
        ctx: The time now, settings and zone.

    Returns:
        Field errors by dotted path; empty when the item is valid.
    """
    if not isinstance(item, dict):
        return {"item": "Send the item as a JSON object."}
    errors = check_known_keys(item, EDITABLE_FIELDS)
    errors.update({field: "Fill this in." for field in REQUIRED_FIELDS - item.keys()})
    if "name" in item:
        _put(errors, "name", check_text(item["name"], MAX_NAME_CHARS, required=False))
    if "owner" in item and not is_owner(item["owner"]):
        errors["owner"] = 'Use "owner", "main" or "agent:<id>".'
    if "cooldown_minutes" in item:
        _put(
            errors,
            "cooldown_minutes",
            check_int(item["cooldown_minutes"], 0, MAX_COOLDOWN_MINUTES, what="minutes"),
        )
    if "trigger" in item:
        errors.update(validate_trigger(item["trigger"], ctx))
    if "action" in item:
        errors.update(_check_action(item["action"]))
    if "conditions" in item:
        errors.update(check_conditions(item["conditions"]))
    if "limits" in item:
        errors.update(check_limits(item["limits"], ctx))
    # Rules across fields, once the owner and the action are each valid on their own.
    is_checked = not any(field == "owner" or field.startswith("action") for field in errors)
    if is_checked and item.keys() >= REQUIRED_FIELDS:
        errors.update(check_action_rules(item, ctx))
    return errors


def validate_trigger(trigger: object, ctx: CheckContext) -> Errors:
    """Check a trigger on its own (the preview uses this), keyed "trigger.<field>"."""
    if not isinstance(trigger, dict):
        return {"trigger": "This must be a trigger object with a kind."}
    kind = trigger_kind(trigger.get("kind")) if isinstance(trigger.get("kind"), str) else None
    if kind is None:
        return {"trigger.kind": f"Pick one of: {', '.join(trigger_kinds())}."}
    return {f"trigger.{field}": words for field, words in kind.validate(trigger, ctx).items()}


def prepare_for_save(item: dict, ctx: CheckContext) -> dict:
    """A valid item with what its trigger leaves to the save time filled in."""
    kind = trigger_kind(item["trigger"]["kind"])
    if kind is None or kind.prepare_to_save is None:
        return item
    return {**item, "trigger": kind.prepare_to_save(item["trigger"], ctx)}


def _check_action(action: object) -> Errors:
    if not isinstance(action, dict):
        return {"action": "This must be an action object with a kind."}
    kind = action_kind(action.get("kind")) if isinstance(action.get("kind"), str) else None
    if kind is None:
        return {"action.kind": f"Pick one of: {', '.join(action_kinds())}."}
    return {f"action.{field}": words for field, words in kind.validate(action).items()}


def _put(errors: Errors, field: str, error: str | None) -> None:
    if error:
        errors[field] = error
