"""The tool-down trigger: a set-up Signal tool goes Down (polled from `setup status --json`).

Shape:
  {"kind": "tool_down", "tool": "any" | "<tool id>", "every_minutes": 10}

`setup status --json` prints one row per tool: {id, name, state ("active" | "down" |
"not_set_up"), words, fix, active, ...}. A tool is down when its state is "down" and its
Active switch isn't off (a switched-off tool is down on purpose). Each tool fires once
when it goes down, and again only after a poll has seen it recover.
"""

import json
import re

from signal_scheduler.checks import CheckContext, Errors, check_known_keys
from signal_scheduler.client import ToolCliError
from signal_scheduler.triggers.checked import EVERY_FIELD, check_every, poll_every
from signal_scheduler.triggers.event import Fired, PollContext, Polled, PollError
from signal_scheduler.triggers.kind import TriggerKind

KIND = "tool_down"
ANY_TOOL = "any"
DOWN = "down"
TOOL_ID_PATTERN = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")


def _validate(spec: dict, ctx: CheckContext) -> Errors:
    errors = check_known_keys(spec, {"kind", "tool", EVERY_FIELD})
    tool = spec.get("tool")
    if not isinstance(tool, str) or not TOOL_ID_PATTERN.fullmatch(tool):
        errors["tool"] = f'Use "{ANY_TOOL}" or a tool\'s id, such as "mail".'
    errors.update(check_every(spec, ctx))
    return errors


def _describe(spec: dict) -> str:
    tool = spec["tool"]
    return "When any tool goes down" if tool == ANY_TOOL else f"When the {tool} tool goes down"


def _down_rows(ctx: PollContext) -> dict[str, dict]:
    """The tools that are down now, by id.

    Raises:
        PollError: setup couldn't be asked or printed no tool rows.
    """
    try:
        result = ctx.run_tool("setup", ["status", "--json"])
    except ToolCliError as error:
        raise PollError(f"couldn't ask setup: {error}") from error
    try:
        rows = json.loads(result.stdout) if result.is_ok else None
    except ValueError:
        rows = None
    if not isinstance(rows, list):
        raise PollError("setup status --json printed no tool rows")
    return {
        row["id"]: row
        for row in rows
        if isinstance(row, dict)
        and isinstance(row.get("id"), str)
        and row.get("state") == DOWN
        and row.get("active") is not False
    }


def _poll(spec: dict, ctx: PollContext) -> Polled:
    """Fire for each chosen tool newly down; memory: {"down": [tool ids]}."""
    down = _down_rows(ctx)
    was_down = set(ctx.memory.get("down", []))
    fired = []
    for tool, row in sorted(down.items()):
        if tool in was_down or spec["tool"] not in (ANY_TOOL, tool):
            continue
        name = row.get("name") if isinstance(row.get("name"), str) else tool
        details = {"tool": tool, "name": name, "words": row.get("words"), "fix": row.get("fix")}
        fired.append(
            Fired(
                key=f"down:{tool}:{ctx.now.isoformat()}",
                title=f"{name} is down",
                payload=json.dumps(details, ensure_ascii=True),
            )
        )
    return Polled(fired, {"down": sorted(down)})


KINDS = {
    KIND: TriggerKind(
        name=KIND,
        validate=_validate,
        describe=_describe,
        checked=poll_every,
        poll=_poll,
    ),
}
