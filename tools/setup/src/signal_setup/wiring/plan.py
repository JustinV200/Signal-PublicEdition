"""What setup wires into Claude Code, worked out from the tools that are done.

Only finished tools (and their finished optional steps) contribute MCP servers,
permission rules, hooks and the status line, each with one plain consent line saying
what that lets Claude do. Skipped or unfinished tools get nothing, and neither do tools
switched off with `setup active <tool> off` (the `inactive` ids the callers pass in).
"""

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any, NamedTuple

from signal_setup import progress
from signal_setup.platforms import venv_python
from signal_setup.registry import Hook, Tool
from signal_setup.wiring.consent import Grants, consent_line


@dataclass(frozen=True)
class Plan:
    """Everything setup would write, for the summary and for the writers."""

    tools: tuple[str, ...]
    mcp_servers: tuple[str, ...]
    allow: tuple[str, ...]
    hooks: tuple[tuple[str, Hook], ...]  # (tool id, hook)
    statusline: bool
    # One plain line per tool, for the consent page (consent.consent_line).
    consent: tuple[str, ...] = ()
    # The tool skills to install: (tool id, skill name), from the tools' registry `skills`.
    skills: tuple[tuple[str, str], ...] = ()
    # The set-up, Active tools outside `tools` (found set up by hand), as their own plan.
    # The writers keep only what the ledger already owns of it (approvals, rules, hooks),
    # with each owned server swapped for the example's current entry, so .mcp.json follows
    # the example on every wire. Nothing new is added for them.
    found: "Plan | None" = None


class _Adds(NamedTuple):
    """What one finished tool adds: its MCP servers, allow rules and two step flags."""

    servers: list[str]
    allow: list[str]
    statusline: bool
    runs_claude: bool  # a done step registers an unattended Claude run


def _adds(data: dict[str, Any], tool: Tool) -> _Adds:
    """The tool's own servers and rules, plus those of its finished steps."""
    servers, allow = list(tool.mcp), list(tool.permissions)
    statusline = runs_claude = False
    for step in tool.steps:
        if progress.step_status(data, tool.id, step.id) != progress.DONE:
            continue
        servers += step.mcp
        allow += step.permissions
        statusline = statusline or step.statusline
        runs_claude = runs_claude or step.unattended_claude
    return _Adds(servers, allow, statusline, runs_claude)


def _grants(adds: _Adds, allowed: list[str], tool: Tool) -> Grants:
    """The consent page's view of a tool: its filtered rules, skills and step results."""
    return Grants(allowed, bool(adds.servers), adds.statusline, adds.runs_claude, tool.skills)


def _is_for_wired_server(rule: str, servers: list[str]) -> bool:
    """False for an `mcp__<server>` rule whose server isn't wired (a rule for nothing)."""
    if not rule.startswith("mcp__"):
        return True
    return rule.removeprefix("mcp__").split("__")[0] in servers


def build(
    tools: tuple[Tool, ...],
    data: dict[str, Any],
    platform: str,
    inactive: Collection[str] = (),
    set_up_data: dict[str, Any] | None = None,
) -> Plan:
    """The plan for every tool in `tools` whose status in `data` is done, less `inactive`.

    `inactive` holds the ids switched off (active.inactive_tools): wire leaves them out,
    so it never adds their servers, rules or hooks back, and takes out what it added.
    `set_up_data` is `data` with the tools found set up by hand laid over it
    (detect.find); the tools done only there become `found`.
    """
    done = _done(tools, data, platform, inactive)
    adds = {t.id: _adds(data, t) for t in done}
    servers = list(dict.fromkeys(s for t in done for s in adds[t.id].servers))
    # Each tool's rules, less those for a server nobody wires (they'd be rules for nothing).
    allowed = {
        t.id: [r for r in dict.fromkeys(adds[t.id].allow) if _is_for_wired_server(r, servers)]
        for t in done
    }
    return Plan(
        tools=tuple(t.id for t in done),
        mcp_servers=tuple(servers),
        allow=tuple(dict.fromkeys(r for t in done for r in allowed[t.id])),
        hooks=tuple((t.id, hook) for t in done for hook in t.hooks),
        statusline=any(adds[t.id].statusline for t in done),
        consent=tuple(consent_line(t, _grants(adds[t.id], allowed[t.id], t)) for t in done),
        skills=tuple((t.id, name) for t in done for name in t.skills),
        found=_found(tools, set_up_data, platform, inactive, done),
    )


def _done(
    tools: tuple[Tool, ...], data: dict[str, Any], platform: str, inactive: Collection[str]
) -> list[Tool]:
    """The tools in `tools` done in `data` and not switched off."""
    return [
        t
        for t in tools
        if t.id not in inactive and progress.tool_status(data, t, platform) == progress.DONE
    ]


def _found(
    tools: tuple[Tool, ...],
    set_up_data: dict[str, Any] | None,
    platform: str,
    inactive: Collection[str],
    planned: list[Tool],
) -> Plan | None:
    """The plan of the set-up, Active tools in `set_up_data` that `planned` leaves out."""
    if set_up_data is None:
        return None
    others = [t for t in _done(tools, set_up_data, platform, inactive) if t not in planned]
    return build(tuple(others), set_up_data, platform)


def hook_entry(root: Path, tool_id: str, hook: Hook, platform: str) -> dict[str, Any]:
    """The settings.json command hook for `hook`, run in exec form with the tool's venv Python."""
    args = ["-I", "-m", hook.module] if hook.isolated else ["-m", hook.module]
    entry: dict[str, Any] = {
        "type": "command",
        "command": venv_python(root, tool_id, platform),
        "args": args,
    }
    if hook.timeout:
        entry["timeout"] = hook.timeout
    if hook.is_async:
        entry["async"] = True
    return entry
