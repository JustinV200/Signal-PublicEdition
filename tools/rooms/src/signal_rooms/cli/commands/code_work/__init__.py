"""The commands of the later code features, one module each (commands/ itself is nearly full)."""

import argparse

from signal_rooms.cli.commands.code_work import ask, share


def register(commands: argparse._SubParsersAction) -> None:
    """Add each feature's commands."""
    ask.register(commands)
    share.register(commands)
