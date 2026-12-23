"""The threshold trigger: a number in an allowed command's JSON output crosses a line.

  {"kind": "threshold", "command": "usage-show", "field": "five_hour.pct", "above": 80}

`command` names an entry of the allowed commands list (k05), never an argv, and it runs
only under the same rules as a tool_command action: `[commands]` is read once, must
match the latest desktop approval, and must pass the list's checks before its entry is
launched through `uv run --project tools/<tool>`. `field` is a dotted path into the
JSON (a number picks a list item). Give exactly one of `above` or `below`. It fires once
each time the value goes from not past the line to past it; the first check is a
baseline. Only the value is handed on, never the rest of the output.
"""

import math
import re

from signal_scheduler.checks import CheckContext, Errors
from signal_scheduler.commands import (
    CommandListError,
    check_approval,
    checked_list,
    launch_argv,
    load_command_list,
    read_raw_table,
)
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import (
    WorldError,
    check_spec,
    parse_json_output,
    track_state,
)
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"command", "field", "above", "below"}
FIELD_PATH = re.compile(r"[A-Za-z0-9_-]{1,60}(\.[A-Za-z0-9_-]{1,60}){0,9}")


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a threshold trigger (the command must be in the list as it is now;
    approval is checked when it runs, as for tool_command)."""
    errors = check_spec(spec, FIELDS, ctx)
    error = _check_command(spec.get("command"), ctx)
    if error:
        errors["command"] = error
    field = spec.get("field")
    if not isinstance(field, str) or not FIELD_PATH.fullmatch(field):
        errors["field"] = "Give a dotted path into the output, such as five_hour.pct."
    if ("above" in spec) == ("below" in spec):
        errors["above"] = "Give either above or below, not both or neither."
    elif not _is_number(spec.get("above", spec.get("below"))):
        errors["above" if "above" in spec else "below"] = "This must be a number."
    return errors


def describe(spec: dict) -> str:
    """'five_hour.pct from usage-show goes above 80'."""
    side = "above" if "above" in spec else "below"
    return f"{spec['field']} from {spec['command']} goes {side} {spec[side]}"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Run the allowed command and compare its value with the line.

    Raises:
        WorldError: The list isn't approved as it stands, the entry is gone, it failed,
            or the field isn't a number.
    """
    output = parse_json_output(sources.run_command(_launch(spec, sources)), spec["command"])
    value = pick_field(output, spec["field"])
    side = "above" if "above" in spec else "below"
    line = spec[side]
    is_past = value > line if side == "above" else value < line
    has_changed, memory = track_state(is_past, memory)
    if not (has_changed and is_past):
        return memory, None
    data = {
        "source": "threshold",
        "command": spec["command"],
        "field": spec["field"],
        "value": value,
        side: line,
    }
    return memory, make_event(f"{describe(spec)}: now {value}", "", data)


def pick_field(data: object, path: str) -> float:
    """The number at `path` ("a.b.0.c") in `data`.

    Raises:
        WorldError: The path doesn't lead to a number.
    """
    for key in path.split("."):
        if isinstance(data, list) and key.isdigit() and int(key) < len(data):
            data = data[int(key)]
        elif isinstance(data, dict) and key in data:
            data = data[key]
        else:
            raise WorldError(f"the output has no {path}")
    if not _is_number(data):
        raise WorldError(f"{path} in the output isn't a number")
    return data  # type: ignore[return-value]  # checked just above


def _launch(spec: dict, sources: Sources) -> list[str]:
    """The approved entry's launch argv, from one read of `[commands]`."""
    try:
        raw = read_raw_table(sources.config_file)
        approval = check_approval(raw, sources.state_dir)
        if approval.reason:
            raise WorldError(approval.reason)
        commands = checked_list(raw)
    except (CommandListError, OSError) as error:
        raise WorldError(f"couldn't check the allowed commands: {error}") from error
    if spec["command"] not in commands:
        raise WorldError(f"there's no allowed command named {spec['command']}")
    try:
        return launch_argv(commands[spec["command"]])
    except ValueError as error:
        raise WorldError(f"can't run {spec['command']}: {error}") from error


def _check_command(name: object, ctx: CheckContext) -> str | None:
    try:
        commands = load_command_list(ctx.config_file)
    except CommandListError as error:
        return f"Can't check it: {error}."
    if isinstance(name, str) and name in commands:
        return None
    known = ", ".join(sorted(commands)) or "none yet (add them in Scheduler > Advanced)"
    return f"Name an allowed command. Allowed: {known}."


def _is_number(value: object) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool) and math.isfinite(value)


KIND = TriggerKind(
    name="threshold",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
