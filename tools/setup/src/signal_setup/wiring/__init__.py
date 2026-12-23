"""Wiring: turn finished tools into Claude Code config (MCP servers, permissions, hooks).

Public API: build_plan, wire_plan (the plan `setup wire` writes), apply_plan,
summary_lines, wired_tools (read-only: which finished tools are already in the config),
set_tool_wiring and tool_servers (one tool in or out when `setup active` switches it,
toggle.py), skill_hint (status words for a tool's skills, skills/), WiringError,
check_object, and the small edits setup makes.

apply_plan keeps a ledger of every entry it adds (ledger.py, .setup/ledger.json), and
takes out or replaces only entries that ledger lists: nothing the owner made by hand.
It also syncs packages/mcpshim when the plan's servers start through it.
"""

import sys
from collections.abc import Callable, Collection
from pathlib import Path
from typing import Any

from signal_setup import registry
from signal_setup.sync import SYNC_COMMAND, is_ready, sync_shim, uses_shim
from signal_setup.wiring import ledger
from signal_setup.wiring import skills as tool_skills
from signal_setup.wiring.edits import EMAIL_PATTERN, set_constant, set_env_value
from signal_setup.wiring.json_file import WiringError, check_object
from signal_setup.wiring.plan import Plan
from signal_setup.wiring.plan import build as build_plan
from signal_setup.wiring.present import wired_tools
from signal_setup.wiring.skills import skill_hint, write_skills
from signal_setup.wiring.toggle import set_tool_wiring, tool_servers
from signal_setup.wiring.writers import (
    MCP_FILE,
    SETTINGS_FILE,
    untemplated_servers,
    write_mcp,
    write_settings,
    write_statusline,
)

USER_SETTINGS = Path.home() / ".claude" / "settings.json"

__all__ = [
    "EMAIL_PATTERN",
    "Plan",
    "WiringError",
    "apply_plan",
    "build_plan",
    "check_object",
    "set_constant",
    "set_env_value",
    "set_tool_wiring",
    "skill_hint",
    "summary_lines",
    "tool_servers",
    "wire_plan",
    "wired_tools",
]


def wire_plan(
    root: Path,
    data: dict[str, Any],
    platform: str,
    inactive: Collection[str],
    find_set_up: Callable[[], dict[str, Any]],
) -> Plan:
    """The plan `setup wire` writes: every finished, Active tool, plus `found`.

    `find_set_up` gives the progress with tools found set up by hand laid over it
    (detect.find). It runs those tools' quick checks, so it's called only when the ledger
    owns an entry the plan leaves out: only then can a found tool's share change anything.
    """
    tools = registry.load()
    plan = build_plan(tools, data, platform, inactive)
    if not _owns_outside(ledger.load(root), plan):
        return plan
    return build_plan(tools, data, platform, inactive, find_set_up())


def _owns_outside(added: ledger.Ledger, plan: Plan) -> bool:
    """True when the ledger has a server, approval, rule, hook or skill the plan doesn't.

    Hooks match by module alone. That is enough: a ledger hook whose module is in the plan
    belongs to a tool with a finished record, the plan holds all of that tool's hooks, and a
    tool with a record is never a found candidate, so detection could add nothing for it.
    """
    modules = {hook.module for _, hook in plan.hooks}
    skills = {name for _, name in plan.skills}
    return (
        any(name not in skills for name in added.skills)
        or any(name not in plan.mcp_servers for name in [*added.servers, *added.enabled])
        or any(rule not in plan.allow for rule in added.allow)
        or any(not modules & set(r["hook"].get("args") or []) for r in added.hooks)
    )


def summary_lines(plan: Plan) -> list[str]:
    """The consent summary shown before the one confirmation.

    First the plain lines (one per tool: what Claude may do without asking), then one
    blank line, then the exact entries. The setup window splits at that blank line and
    folds the exact entries under Show exact entries.
    """
    # Not "everything else asks": the owner's own settings (a permission mode such as
    # bypassPermissions included) are kept, and scheduled runs set their own flags.
    kept = "Your own permission settings, mode included, stay as they are."
    if plan.consent:
        plain = [*plan.consent, f"Setup auto-approves nothing else. {kept}"]
    else:
        plain = [f"No tool is finished yet, so setup adds nothing. {kept}"]
    return [*plain, "", *_exact_lines(plan)]


def _exact_lines(plan: Plan) -> list[str]:
    """Every server, allow rule and hook the plan writes, and the files they go in."""
    hooks = sorted({f"{h.event}: {tool} ({h.module})" for tool, h in plan.hooks})
    lines = [
        f"Tools to wire: {', '.join(plan.tools) or 'none'}",
        f"MCP servers (.mcp.json): {', '.join(plan.mcp_servers) or 'none'}",
        "Auto-approved in Claude Code (.claude/settings.local.json):",
    ]
    lines += [f"  {rule}" for rule in plan.allow] or ["  nothing"]
    lines += ["Hooks (.claude/settings.local.json):"] + ([f"  {h}" for h in hooks] or ["  none"])
    if plan.skills:
        lines.append(f"Skills (~/.claude/skills): {', '.join(name for _, name in plan.skills)}")
    if plan.statusline:
        lines.append(f"Status line: usage's, in {USER_SETTINGS}")
    return lines


def _say(line: str) -> None:
    """A progress line, on stderr: `setup wire`'s stdout is JSON."""
    print(line, file=sys.stderr, flush=True)


def _ready_shim(root: Path, plan: Plan) -> list[str]:
    """Sync the MCP shim when the plan's servers need it and it isn't ready; a note if
    that didn't work (the config is written all the same)."""
    if not uses_shim(root, plan.mcp_servers) or is_ready(root):
        return []
    _say("Installing the MCP launcher (packages/mcpshim); this can take a minute...")
    if sync_shim(root, _say):
        return []
    return [
        "The MCP launcher wasn't installed or updated, so Claude may not be able to start "
        f"these tools (see the lines above). Run: {SYNC_COMMAND}"
    ]


def apply_plan(root: Path, plan: Plan, platform: str) -> list[str]:
    """Write the plan. Returns notes for the user (a status line that was kept, a server
    .mcp.example.json has no entry for, a skill left alone, an MCP launcher not installed).

    Syncs packages/mcpshim first when a server in the plan starts through it.

    Adds the plan's servers, rules, hooks and tool skills (skills/) that aren't there yet and
    records each in the ledger; takes out what the ledger says setup added that the plan
    no longer has.
    Every entry setup didn't add stays as it is, the plan's own included: where the plan
    wants a server or hook the owner already made, theirs is left alone. With no ledger,
    setup added nothing, so nothing is taken out.

    Raises WiringError, with one sentence for the user, when a file can't be safely
    rewritten; that file is left as it was. A file that isn't a JSON object is refused
    before any file is written, so that refusal changes nothing.
    """
    targets = [root / MCP_FILE, root / SETTINGS_FILE, *([USER_SETTINGS] if plan.statusline else [])]
    for path in targets:
        check_object(path)
    shim_notes = _ready_shim(root, plan)
    # Saved after each file: a later file's refusal mustn't lose what an earlier one recorded.
    notes = shim_notes + [
        f"Approved {name}, but .mcp.example.json has no entry for it: add its server to "
        f".mcp.json by hand (see tools/{name}/README.md)."
        for name in untemplated_servers(root, plan)
    ]
    added = write_mcp(root, plan, ledger.load(root))
    ledger.save(root, added)
    added = write_settings(root, plan, added, platform)
    ledger.save(root, added)
    added, skill_notes = write_skills(root, plan, added, tool_skills.USER_SKILLS)
    ledger.save(root, added)
    notes += skill_notes
    if not plan.statusline:
        return notes
    added, is_usage = write_statusline(root, USER_SETTINGS, platform, added)
    ledger.save(root, added)
    if is_usage:
        return notes
    return [*notes, f"Kept your own status line in {USER_SETTINGS}; see tools/usage/README.md."]
