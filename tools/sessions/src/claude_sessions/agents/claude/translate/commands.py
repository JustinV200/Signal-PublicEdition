"""Claude Code's commands as CommandInfo rows: Signal's session commands plus the CLI's own (D13).

The CLI lists its commands in the initialize response (get_server_info()
["commands"]) with descriptions and aliases, and its init message names the
ones that only work in a terminal (sdk-questions-commands.md item 5). A CLI
command that is also a session command (/clear, /compact, /model, /context,
or /usage, whose alias is /cost) is folded into that session row, so its
other names (/reset, /new, /stats) still count as taken.
"""

import logging
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from claude_sessions.agents.commands import CommandInfo, CommandKind, session_commands

logger = logging.getLogger(__name__)

AGENT_NAME = "claude"
# The session commands the Claude adapter drives: /clear and /compact are the CLI's own
# commands, /model is set_model, /stop is interrupt, and the console answers /context,
# /cost and /help from the tree and this list. Not in the CLI's list: help and stop.
DRIVEN_SESSION_COMMANDS = frozenset(
    {"clear", "compact", "model", "stop", "context", "cost", "help"}
)
TERMINAL_ONLY_REASON = "It works only in a Claude Code terminal, not in a Signal session."


def claude_commands(
    server_info: Mapping[str, Any] | None, init: Mapping[str, Any] | None
) -> list[CommandInfo]:
    """Every command a Claude session offers: the session rows, then the CLI's prompt commands.

    Args:
        server_info: The CLI's initialize response, or None before it connected.
        init: The latest system/init message's data, or None before the first turn
            (then no command is known to be terminal-only).

    Returns:
        The rows, session commands first, the CLI's in the CLI's order.
    """
    session_rows = {row.name: row for row in session_commands(AGENT_NAME, DRIVEN_SESSION_COMMANDS)}
    terminal_only = set((init or {}).get("terminal_slash_commands") or ())
    prompt_rows: list[CommandInfo] = []
    for entry in (server_info or {}).get("commands") or ():
        row = _cli_row(entry, terminal_only)
        if row is None:
            continue
        taken = next((name for name in (row.name, *row.aliases) if name in session_rows), None)
        if taken is None:
            prompt_rows.append(row)
        else:
            session_rows[taken] = _fold_names(session_rows[taken], row)
    return [*session_rows.values(), *prompt_rows]


def _cli_row(raw_entry: Any, terminal_only: set[str]) -> CommandInfo | None:
    """One CLI command entry as a prompt row, or None (logged) when it is malformed."""
    entry = raw_entry if isinstance(raw_entry, dict) else {}
    name, aliases = entry.get("name"), entry.get("aliases") or []
    if not isinstance(name, str) or not name or not isinstance(aliases, list):
        logger.warning("Skipped a malformed command from Claude Code: %r", raw_entry)
        return None
    description = entry.get("description")
    row = CommandInfo(
        name,
        description if isinstance(description, str) else "",
        CommandKind.PROMPT,
        aliases=tuple(alias for alias in aliases if isinstance(alias, str)),
    )
    if name in terminal_only:
        return replace(row, supported=False, reason=TERMINAL_ONLY_REASON)
    return row


def _fold_names(session_row: CommandInfo, cli_row: CommandInfo) -> CommandInfo:
    """The session row with the CLI command's other names added as aliases."""
    names = (cli_row.name, *cli_row.aliases)
    extra = tuple(
        name for name in names if name != session_row.name and name not in session_row.aliases
    )
    return replace(session_row, aliases=session_row.aliases + extra)
