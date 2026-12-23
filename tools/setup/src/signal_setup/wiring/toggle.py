"""Wiring one tool in or out when its Active switch flips (`setup active`), and only it.

A full `setup wire` would also add every other finished tool the owner hasn't agreed to
add yet, so a switch works on the one tool's share of the ledger instead: its servers,
its allow rules (its own and its steps'), its hooks and its skills. Off merges an empty plan
over that share, which takes out exactly what setup added for the tool and nothing the owner made;
on merges the tool's own plan back. Everything else, in the files and in the ledger,
stays as it is.

Then the approval lists in .claude/settings.local.json: off takes the tool's servers out
of `enabledMcpjsonServers` (setup's entries and any the owner approved by hand) and puts
them in `disabledMcpjsonServers`, so a new Claude Code session loads neither. Taking them
out of the enabled list matters: setup approves servers there (writers.ENABLED_KEY), and
the disabled list alone would leave that approval in place. On takes them out of the
disabled list; the rewire has put them back in the enabled one.
"""

from collections.abc import Callable, Collection
from dataclasses import replace
from pathlib import Path
from typing import Any

from signal_setup.registry import Tool
from signal_setup.wiring import ledger
from signal_setup.wiring import skills as tool_skills
from signal_setup.wiring.json_file import check_object, update_json_file
from signal_setup.wiring.ledger import Ledger
from signal_setup.wiring.plan import Plan, build
from signal_setup.wiring.skills import write_skills
from signal_setup.wiring.writers import (
    BACKUP_DIR,
    ENABLED_KEY,
    MCP_FILE,
    SETTINGS_BACKUP,
    SETTINGS_FILE,
    put,
    section,
    write_mcp,
    write_settings,
)

DISABLED_KEY = "disabledMcpjsonServers"
EMPTY_PLAN = Plan(tools=(), mcp_servers=(), allow=(), hooks=(), statusline=False)


def tool_servers(tool: Tool) -> list[str]:
    """Every MCP server `tool` can add: its own and its optional steps', in order."""
    names = [*tool.mcp, *(name for step in tool.steps for name in step.mcp)]
    return list(dict.fromkeys(names))


def _partition(ledger_now: Ledger, tool: Tool) -> tuple[Ledger, Ledger]:
    """(the tool's share of the ledger, the rest). The rest keeps the status line."""
    servers = set(tool_servers(tool))
    rules = {*tool.permissions, *(rule for step in tool.steps for rule in step.permissions)}
    modules = {hook.module for hook in tool.hooks}

    def is_tools_hook(record: dict[str, Any]) -> bool:
        args = record["hook"].get("args")
        return isinstance(args, list) and any(arg in modules for arg in args)

    def share(keep: Callable[[bool], bool]) -> Ledger:
        return Ledger(
            servers={n: e for n, e in ledger_now.servers.items() if keep(n in servers)},
            enabled=[n for n in ledger_now.enabled if keep(n in servers)],
            allow=[r for r in ledger_now.allow if keep(r in rules)],
            hooks=[h for h in ledger_now.hooks if keep(is_tools_hook(h))],
            skills={n: d for n, d in ledger_now.skills.items() if keep(n in tool.skills)},
        )

    mine, rest = share(lambda is_its: is_its), share(lambda is_its: not is_its)
    return mine, replace(rest, statusline=ledger_now.statusline)


def _join(rest: Ledger, mine: Ledger) -> Ledger:
    """The whole ledger again, from the untouched rest and the tool's new share."""
    return Ledger(
        servers={**rest.servers, **mine.servers},
        enabled=[*rest.enabled, *mine.enabled],
        allow=[*rest.allow, *mine.allow],
        hooks=[*rest.hooks, *mine.hooks],
        statusline=rest.statusline,
        skills={**rest.skills, **mine.skills},
    )


def set_approval(root: Path, servers: Collection[str], is_active: bool) -> None:
    """Refuse `servers` (is_active False) or lift that refusal (True).

    Args:
        root: The repo root.
        servers: The switched tool's MCP server names.
        is_active: The tool's new Active state.

    Raises:
        WiringError: The file can't be safely rewritten (json_file.update_json_file), or
            one of the two lists isn't a list. The file is left as it was.
    """
    path = root / SETTINGS_FILE

    def merge(settings: dict[str, Any]) -> dict[str, Any]:
        enabled = section(settings, ENABLED_KEY, list, path)
        disabled = section(settings, DISABLED_KEY, list, path)
        if is_active:
            put(settings, DISABLED_KEY, [name for name in disabled if name not in servers])
            return settings
        put(settings, ENABLED_KEY, [name for name in enabled if name not in servers])
        put(settings, DISABLED_KEY, disabled + [n for n in servers if n not in disabled])
        return settings

    update_json_file(path, root / BACKUP_DIR / SETTINGS_BACKUP, merge)


def set_tool_wiring(
    root: Path, tool: Tool, data: dict[str, Any], platform: str, is_active: bool
) -> list[str]:
    """Wire `tool` back in (is_active) or take it out, and set its servers' approval.

    Args:
        root: The repo root.
        tool: The switched tool.
        data: The progress, with tools found set up by hand laid over it (detect.find),
            so a tool set up by hand gets its plan back on.
        platform: The current platform.
        is_active: The tool's new Active state.

    Returns:
        Notes about its skills (one the user made or changed was left alone), often none.

    Raises:
        WiringError: A config file can't be safely rewritten; it is left as it was, and the
            ledger still says what setup's entries are.
    """
    for path in (root / MCP_FILE, root / SETTINGS_FILE):
        check_object(path)
    plan = build((tool,), data, platform) if is_active else EMPTY_PLAN
    mine, rest = _partition(ledger.load(root), tool)
    # Saved after each file, as apply_plan does: a later refusal mustn't lose a record.
    mine = write_mcp(root, plan, mine)
    ledger.save(root, _join(rest, mine))
    mine = write_settings(root, plan, mine, platform)
    ledger.save(root, _join(rest, mine))
    mine, notes = write_skills(root, plan, mine, tool_skills.USER_SKILLS)
    ledger.save(root, _join(rest, mine))
    set_approval(root, tool_servers(tool), is_active)
    return notes
