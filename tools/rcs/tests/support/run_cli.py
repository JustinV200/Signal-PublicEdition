"""Runs the real `rcs` CLI against a temp state folder, as a separate process for tests.

Usage: python run_cli.py STATE_DIR BRIEF_DIR COUNT ARG... runs `rcs ARG...` COUNT
times in this one process. StatePaths and BriefPaths are pointed at the temp
folders, so the real .state and brief are never touched; everything else
(argparse, the notify command, the lock, the ledger, the fake gmcli named in
STATE_DIR/rcs.toml) is the production path.
"""

import importlib
import sys
from pathlib import Path

from signal_brief import BriefPaths

from rcs_tool.cli import commands
from rcs_tool.config import StatePaths

# The module, not rcs_tool.cli.main (the package re-exports the function under that name).
cli_main = importlib.import_module("rcs_tool.cli.main")


def run() -> int:
    """Run the CLI COUNT times; the first non-zero exit code wins."""
    state_dir, brief_dir, count, *args = sys.argv[1:]
    cli_main.StatePaths = lambda: StatePaths(Path(state_dir))
    commands.BriefPaths = lambda: BriefPaths(Path(brief_dir), Path(brief_dir) / "sleep.json")
    for _ in range(int(count)):
        code = cli_main.main(args)
        if code:
            return code
    return 0


if __name__ == "__main__":
    sys.exit(run())
