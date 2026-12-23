"""Run one composer command (plan D7): session commands to daemon ops, the rest framed to main.

`run_command` resolves the typed name against the agent's command list and the
skill catalog, refuses what it can't run (with the reason in words), and returns
a CommandResult: either text to show (a readout, or a note that an op ran) or a
framed ConsoleRequest the caller sends to main through the dispatcher.
"""

from dataclasses import dataclass
from typing import Any

from signal_console.agents.client import DaemonClient
from signal_console.agents.commands.framing import framed_request
from signal_console.agents.commands.listing import SKILL_KIND, command_list
from signal_console.agents.commands.readouts import context_text, cost_text, find_node, help_text
from signal_console.agents.messages import ConsoleRequest
from signal_console.skills.catalog import SkillSource

# Session commands that are one daemon op on the agent: name -> (op, the argument naming the agent).
# /stop is `interrupt`: it stops this agent's turn only, never its managers'.
AGENT_OPS = {"clear": ("clear", "id"), "compact": ("compact", "id"), "stop": ("interrupt", "id")}
READOUTS = frozenset({"context", "cost", "help"})
DONE_TEXT = {"clear": "Cleared.", "compact": "Compacting.", "stop": "Stopped."}
# Skills and the CLI's own commands are framed to main, a cloud agent.
PRIVATE_REFUSAL = (
    "Skills and /commands like this one go through Main, a cloud agent, so a private job can't "
    "run them. Nothing was sent."
)


class CommandRefused(ValueError):  # noqa: N818 (a refusal, not a failure)
    """The command can't run; the message says why, in words the owner can read."""


@dataclass(frozen=True)
class CommandResult:
    """What a command came to: text to show, or a framed request to send main (never both)."""

    text: str | None = None
    request: ConsoleRequest | None = None


async def run_command(  # noqa: PLR0913 (one door: who, what, and where skills live)
    daemon: DaemonClient,
    agent: str,
    name: str,
    args: str,
    source: str | None,
    sources: list[SkillSource],
    via: str | None = None,
) -> CommandResult:
    """Run `/name args` for the agent.

    Args:
        daemon: The sessions daemon client.
        agent: The composer's agent id.
        name: The command or skill name, with or without its slash.
        args: The text after the name.
        source: The picked skill's folder path, or None (the agent's own command).
        sources: The skill folders to read.
        via: PHONE_VIA when it came through the phone door.

    Raises:
        CommandRefused: Unknown, unsupported, or ambiguous (a name several sources share
            needs `source`), a /model with no model, or a skill or prompt command for a
            private agent.
        DaemonError: The daemon is unreachable or refused.
        RequestError: The framed request is too long to send.
    """
    rows = await command_list(daemon, agent, sources)
    row = _resolve(rows, name.strip().lstrip("/").lower(), source)
    if not row["supported"]:
        raise CommandRefused(row["reason"] or f"/{row['name']} can't run here.")
    # Before anything is framed, so the text is never echoed, stored or sent.
    if row["kind"] != "session" and await _is_private(daemon, agent):
        raise CommandRefused(PRIVATE_REFUSAL)
    if row["kind"] == SKILL_KIND:
        return _framed(row, args, via)
    if row["kind"] == "prompt":
        # listing.py dropped every prompt row a catalog skill shares a name with, so the
        # ones left are the CLI's own commands and their names are unique.
        return CommandResult(request=framed_request(row["name"], args, None, True, via))
    return await _session_command(daemon, agent, row["name"], args.strip(), rows)


def _resolve(rows: list[dict[str, Any]], name: str, source: str | None) -> dict[str, Any]:
    """The row `/name` means: the picked skill, else the agent's command, else its only skill."""
    skills = [r for r in rows if r["kind"] == SKILL_KIND and r["name"] == name]
    if source is not None:
        # Only a path the catalog itself listed is bound; anything else is refused.
        picked = next((r for r in skills if r["path"] == source), None)
        if picked is None:
            raise CommandRefused(f"No skill named '{name}' at that source.")
        return picked
    command = next((r for r in rows if r["kind"] != SKILL_KIND and name in _names(r)), None)
    if command is not None:
        return command
    if len(skills) > 1:
        raise CommandRefused(f"{len(skills)} skills are named '{name}'; pick which one to run.")
    if not skills:
        raise CommandRefused(f"There is no command or skill named '{name}'.")
    return skills[0]


async def _is_private(daemon: DaemonClient, agent: str) -> bool:
    """Whether the daemon's tree marks this agent private.

    Raises:
        CommandRefused: The tree has no such agent, so nothing says it isn't private.
    """
    node = find_node(await daemon.call("tree"), agent)
    if node is None:
        raise CommandRefused("That agent isn't in the tree.")
    return node.get("is_private") is True


def _names(row: dict[str, Any]) -> list[str]:
    """A command's name and its aliases."""
    return [row["name"], *row.get("aliases", [])]


def _framed(row: dict[str, Any], args: str, via: str | None) -> CommandResult:
    """A skill as a framed request carrying the source that was picked."""
    request = framed_request(row["name"], args, row["path"], row["unique"], via)
    return CommandResult(request=request)


async def _session_command(
    daemon: DaemonClient, agent: str, name: str, args: str, rows: list[dict[str, Any]]
) -> CommandResult:
    """A session command: its daemon op, or an answer from the tree and the command list."""
    if name in AGENT_OPS:
        op, key = AGENT_OPS[name]
        await daemon.call(op, {key: agent})
        return CommandResult(text=DONE_TEXT[name])
    if name == "model":
        if not args:
            raise CommandRefused("Say which model: /model sonnet")
        await daemon.set_model(agent, args)
        return CommandResult(text=f"Model set to {args}.")
    if name == "help":
        if await _is_private(daemon, agent):
            rows = [row for row in rows if row["kind"] == "session"]
        return CommandResult(text=help_text(rows))
    if name not in READOUTS:
        raise CommandRefused(f"/{name} can't run here.")
    node = find_node(await daemon.call("tree"), agent)
    if node is None:
        raise CommandRefused("That agent isn't in the tree.")
    return CommandResult(text=context_text(node) if name == "context" else cost_text(node))
