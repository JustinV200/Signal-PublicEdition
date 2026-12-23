"""`setup active <tool> on|off [--with-needs] [--with-dependents] [--json]`: the CLI side.

Prints what switch.switch did, in words or (--json) as one object: {tool, active,
switched, blocked_by, messages}. The console's Settings > Tools runs this with --json.
"""

import json
import sys
from dataclasses import asdict
from pathlib import Path

from signal_setup import autostart
from signal_setup.active.switch import Outcome, Request, switch

# Exit codes: 1 Task Scheduler refused a change, 3 needs the user's say (blocked_by), as
# `setup wire` without --yes. A refused switch is a KeyError, so main exits 2.
EXIT_FAILED, EXIT_BLOCKED = 1, 3


def _words(outcome: Outcome, request: Request) -> list[str]:
    """The outcome as lines for a person at the terminal."""
    if outcome.blocked_by:
        names = ", ".join(outcome.blocked_by)
        if request.turn_on:
            return [
                f"{request.tool} needs {names}, which is off. Add --with-needs to turn it on too."
            ]
        return [f"{names} needs {request.tool}. Add --with-dependents to turn it off too."]
    state = "on" if outcome.active else "off"
    return [*outcome.messages, f"Active {state}: {', '.join(outcome.switched)}."]


def run_active(root: Path, request: Request, as_json: bool) -> int:
    """Run one switch and print the outcome. Returns 0, EXIT_BLOCKED or EXIT_FAILED.

    Raises KeyError (exit 2) for a tool that can't be switched so, with the reason, and
    WiringError (exit 1) when a config file was left alone.
    """
    try:
        outcome = switch(root, request, autostart.default_scheduler())
    except RuntimeError as error:  # Task Scheduler refused: its own words, no trace
        print(f"setup active: {error}", file=sys.stderr)
        return EXIT_FAILED
    if as_json:
        print(json.dumps(asdict(outcome), indent=2))
    else:
        print("\n".join(_words(outcome, request)))
    return EXIT_BLOCKED if outcome.blocked_by else 0
