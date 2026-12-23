"""CommandInfo: the commands an agent session offers, and Signal's own session commands (D7, D13).

Every adapter reports its commands through AgentSession.commands(). Session
commands are the ones Signal drives itself (they map to daemon ops or are
answered from the tree); every adapter lists all of them, marking those it
can't do unsupported with a reason. Prompt commands (skills and the agent's
own prompt commands) come from the agent and are named only by its adapter.
"""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum


class CommandKind(StrEnum):
    """How Signal runs a command."""

    # Driven by the daemon or answered locally: /clear is the clear op, /stop interrupts.
    SESSION = "session"
    # Sent to the agent as a prompt (a skill or a prompt command), framed through main (D7).
    PROMPT = "prompt"


@dataclass(frozen=True)
class CommandInfo:
    """One command as the composer and the skill import check see it.

    Attributes:
        name: The command without its slash ("clear", "code-review").
        description: One line saying what it does.
        kind: Session or prompt (see CommandKind).
        supported: False when this agent can't run it here.
        reason: Why it isn't supported, in words, or "" when it is.
        aliases: Other names that run it ("reset" for clear); a skill import
            must not take these either.
    """

    name: str
    description: str
    kind: CommandKind
    supported: bool = True
    reason: str = ""
    aliases: tuple[str, ...] = ()


# Signal's session commands (D7): name to description. Every adapter lists each one.
SESSION_COMMANDS = {
    "clear": "Start a fresh conversation, carrying on from a handoff doc",
    "compact": "Free up context by summarising the conversation so far",
    "model": "Switch the agent's model",
    "stop": "Stop the running turn",
    "context": "Show how full the agent's context is",
    "cost": "Show what the agent's session has cost",
    "help": "List the commands",
}


def session_commands(agent_name: str, supported: Collection[str]) -> list[CommandInfo]:
    """Every session command, with the ones the agent can't do marked unsupported.

    Args:
        agent_name: The adapter's name, for the reason ("claude").
        supported: The session command names the adapter can do.

    Returns:
        One row per SESSION_COMMANDS entry, in its order.
    """
    return [
        CommandInfo(name, description, CommandKind.SESSION)
        if name in supported
        else CommandInfo(
            name,
            description,
            CommandKind.SESSION,
            supported=False,
            reason=f"Agent '{agent_name}' can't do /{name}.",
        )
        for name, description in SESSION_COMMANDS.items()
    ]
