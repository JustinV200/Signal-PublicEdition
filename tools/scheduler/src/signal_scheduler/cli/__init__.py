"""The `scheduler` CLI: list|show|add|edit|pause|resume|delete|run|history|preview [--json].

Public API: main(argv, env), CliEnv.
Depends on: store, history, validate, items, triggers.
"""

from signal_scheduler.cli.env import CliEnv
from signal_scheduler.cli.main import main

__all__ = ["CliEnv", "main"]
