"""The names an import can't take: the agent's commands (plan D13) and other skills' names.

Commands come from the sessions daemon's `commands` op on main, aliases included
(d01: `clear` also answers to `reset` and `new`), so nothing here names Claude's
commands. When the daemon can't answer, the check fails closed: the import or
Approve is refused with the reason, never let through unchecked, re-imports included.
"""

from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from signal_console.agents import DaemonClient, DaemonError
from signal_console.skills.catalog import USER_SOURCE
from signal_console.skills.imports.limits import ImportRefused, NameClash

# The daemon's kind for a command Signal drives itself (/clear, /compact, /model, ...).
SESSION_KIND = "session"


@dataclass(frozen=True)
class CommandNames:
    """The names main's commands take, lowercased, without slashes, aliases included.

    Attributes:
        every: Every command's names (session and prompt; prompt rows include loaded skills).
        session: The session commands' names, which no skill may take, not even a re-import.
    """

    every: frozenset[str]
    session: frozenset[str]


# Returns main's command names (DaemonError when it can't).
CommandSource = Callable[[], Awaitable[CommandNames]]


async def daemon_command_names(daemon: DaemonClient) -> CommandNames:
    """Main's command names and aliases from the daemon's `commands` op.

    Raises:
        DaemonError: The daemon is down, refused, sent a bad reply, or main isn't running.
    """
    reply = await daemon.call("commands", {"agent": await _live_main_id(daemon)})
    rows = reply.get("commands") if isinstance(reply, dict) else None
    if not isinstance(rows, list):
        raise DaemonError("the sessions daemon sent no command list")
    every: set[str] = set()
    session: set[str] = set()
    for row in rows:
        if isinstance(row, dict):
            spellings = _spellings(row.get("name"), *(row.get("aliases") or ()))
            every |= spellings
            if row.get("kind") == SESSION_KIND:
                session |= spellings
    return CommandNames(frozenset(every), frozenset(session))


async def _live_main_id(daemon: DaemonClient) -> str:
    """Main's id from the tree. Never `ensure_main`: a check mustn't restart a stopped main.

    Raises:
        DaemonError: The daemon can't be reached, or main isn't running.
    """
    tree = await daemon.call("tree")
    main = tree.get("main") if isinstance(tree, dict) else None
    if not isinstance(main, dict) or not main.get("is_live") or not main.get("id"):
        raise DaemonError("main isn't running; start it from Home, then try again")
    return main["id"]


async def refuse_taken_name(
    name: str, commands: CommandSource, rows: Iterable[dict[str, Any]], replace_target: Path
) -> bool:
    """Refuse a name a skill or an agent command takes, unless it's the copy Approve replaces.

    The daemon is asked first, every time, so a re-import is refused too while it's
    down (D13). A session command's name is always refused. Otherwise the catalog
    decides: the agent's command list also holds every loaded skill (user, repo and
    plugin), so a name the catalog accounts for is a skill clash (rename, or replace
    your own), not a command. Bundled skills the CLI ships have no catalog row, so
    they stay refused as commands.

    Args:
        name: The import's name.
        commands: The agent's command names (see CommandSource).
        rows: The catalog rows (skills/catalog).
        replace_target: Where Approve installs this name (~/.claude/skills/<name>).

    Returns:
        True when the only clash is the user's own skill at `replace_target` (a re-import).

    Raises:
        NameClash: A command or another skill has the name.
        ImportRefused: The commands can't be read right now.
    """
    names = await _command_names(name, commands)
    if name in names.session:
        _refuse_command_name(name)
    replaces = _refuse_name_clash(name, rows, replace_target)
    if not replaces and name in names.every:
        _refuse_command_name(name)
    return replaces


async def _command_names(name: str, commands: CommandSource) -> CommandNames:
    """The agent's command names, or a refusal in words when the daemon can't say.

    Raises:
        ImportRefused: The commands can't be read right now.
    """
    try:
        return await commands()
    except DaemonError as error:
        raise ImportRefused(
            f"Can't check '{name}' against the agent's commands, because the sessions "
            f"daemon couldn't say ({error.public_text()}). Try again once it's running."
        ) from error


def _refuse_command_name(name: str) -> None:
    """Refuse a skill name that an agent command (or its alias) takes.

    Raises:
        NameClash: Always, so the page offers the rename the words ask for.
    """
    raise NameClash(
        f"'{name}' is an agent command (/{name}), so a skill can't use that name. Rename it.",
        name,
        can_replace=False,
    )


def _refuse_name_clash(name: str, rows: Iterable[dict[str, Any]], replace_target: Path) -> bool:
    """Refuse a name another installed skill uses, unless it's the copy an Approve replaces.

    Args:
        name: The import's name.
        rows: The catalog rows (skills/catalog).
        replace_target: Where Approve installs this name (~/.claude/skills/<name>).

    Returns:
        True when the only clash is the user's own skill at `replace_target` (a re-import).

    Raises:
        NameClash: A repo, plugin or other user skill already has the name (rename only).
    """
    clashes = [row for row in rows if row.get("name") == name]
    others = [
        row
        for row in clashes
        if row.get("source") != USER_SOURCE or Path(row.get("path", "")) != replace_target
    ]
    if others:
        raise NameClash(
            f"The {others[0].get('source')} skill '{name}' already has that name. "
            "Import it under another name.",
            name,
            can_replace=False,
        )
    return bool(clashes)


def _spellings(*values: Any) -> set[str]:
    """Each string value lowercased without a leading "/"."""
    return {value.lower().lstrip("/") for value in values if isinstance(value, str)}
