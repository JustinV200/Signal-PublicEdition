"""Public API of signal_console.agents.commands: the composer's command list and dispatch.

`command_list` merges an agent's commands with the skills catalog; `run_command`
runs one (D7); `framed_request` words the request that carries a skill to main.
"""

from signal_console.agents.commands.dispatch import CommandRefused, CommandResult, run_command
from signal_console.agents.commands.framing import framed_request
from signal_console.agents.commands.listing import command_list

__all__ = ["CommandRefused", "CommandResult", "command_list", "framed_request", "run_command"]
