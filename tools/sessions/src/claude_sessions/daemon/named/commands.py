"""Keeping Claude Code's commands on a named manager for the owner.

A message that starts with "/" is a command to Claude Code: "/clear" or "/model haiku" from an
agent would do what the clear and switch_named ops refuse an agent.
"""

import unicodedata
from collections.abc import Mapping

from claude_sessions.daemon.lookup import find_by_ref
from claude_sessions.daemon.session import ManagedSession, SessionError

COMMAND_WORDS = (
    'The owner set this manager up, so only they can send it a message that starts with "/": '
    "that runs a command. Start with a word instead."
)
# Unicode's separators (Z*) and its control and invisible characters (C*).
_BLANK_CATEGORIES = ("Z", "C")


def refuse_command(
    sessions: Mapping[str, ManagedSession], sender: str | None, target_ref: str, prompt: str
) -> None:
    """Refuse an agent's message to a named manager when it would run a command.

    Args:
        sessions: The daemon's agents by id.
        sender: The agent that sent it, or None for the owner.
        target_ref: The target's id or its Claude session id.
        prompt: The message.

    Raises:
        SessionError: The first character that isn't blank is "/".
    """
    if sender is None or not _starts_command(prompt):
        return
    target = find_by_ref(sessions, target_ref)
    if target is not None and target.record.named:
        raise SessionError(COMMAND_WORDS)


def _starts_command(prompt: str) -> bool:
    """Whether "/" comes first, after any blanks.

    CLI 2.1.354 runs a command only when "/" is the very first character (tried with spaces,
    line ends, a BOM and zero-width characters). Blanks are skipped here all the same, so a
    later CLI that trims them opens no way around this.
    """
    first = next((char for char in prompt if not _is_blank(char)), "")
    return first == "/"


def _is_blank(char: str) -> bool:
    return char.isspace() or unicodedata.category(char).startswith(_BLANK_CATEGORIES)
