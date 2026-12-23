"""The checklist lines only the old PC can write. They travel as the listing's notes.

Words and commands only: never a secret, a config value or a task's arguments.
"""

import json
from collections.abc import Mapping
from pathlib import Path

from signal_fleet.machine import Switches
from signal_fleet.machine.switches import Run
from signal_fleet.move import Note
from signal_fleet.payload import Sources
from signal_fleet.tools import is_set_up, run_tool

TOKEN_VARIABLE = "CLAUDE_CODE_OAUTH_TOKEN"
JOBS_TAKE = "uv run --project tools/jobhunt jobhunt runner take"
# backup's "type it again" lines that a move makes untrue, or that fleet says better.
_NOT_REPEATED = ("rooms", "jobhunt")


def old_lines(
    root: Path, run: Run, switches: Switches, sources: Sources, env: Mapping[str, str], old: str
) -> tuple[Note, ...]:
    """Every line about this PC, `old`.

    Raises:
        FleetError: setup or the switches couldn't be read.
    """
    logins = _vault_lines(root, run, old)
    skipped = (*_NOT_REPEATED, "vault") if logins else _NOT_REPEATED
    lines = [
        Note(f"reenter:{tool}:{what}", f"{tool}: {what}", None)
        for tool, what in sources.reenter
        if tool not in skipped
    ]
    lines += logins
    if is_set_up(root, "jobhunt"):
        lines.append(Note("jobs:take", "Hand the job runner to this PC", JOBS_TAKE))
        words = "Sign in to Google and LinkedIn in the jobs browser profile"
        lines.append(Note("jobs:signin", words, None))
    lines += _unknown_lines(root, run, switches, old)
    if env.get(TOKEN_VARIABLE):
        words = (
            f"The variable {TOKEN_VARIABLE} is set on {old}: agents without a window sign in "
            "with it. Set it on this PC yourself"
        )
        lines.append(Note("token", words, None))
    return tuple(lines)


def _vault_lines(root: Path, run: Run, old: str) -> list[Note]:
    """One line per login in the vault: its id only."""
    if not is_set_up(root, "vault"):
        return []
    done = run_tool(root, run, "vault", "list")
    rows = done.out.decode("utf-8", "replace").splitlines() if done.code == 0 else []
    ids = [row.split("\t")[0] for row in rows if "\t" in row]
    return [
        Note(
            f"vault:{credential}",
            f"The vault login `{credential}` stays on {old}. Add it again here with `vault add`",
            "uv run --project tools/vault vault add --help",
        )
        for credential in ids
    ]


def _unknown_lines(root: Path, run: Run, switches: Switches, old: str) -> list[Note]:
    """The Signal* tasks or signal-* units that setup doesn't know."""
    done = run_tool(root, run, "setup", "autostart")
    try:
        known = {str(row["task"]) for row in json.loads(done.out)}
    except (ValueError, KeyError, TypeError):
        known = set()  # then every one is named, which is the safe side
    known |= {name.removesuffix(".timer") + ".service" for name in known if name.endswith(".timer")}
    return [
        Note(
            f"unknown:{name}",
            f"{name}{f' ({script})' if script else ''} is not part of Signal: it is off on "
            f"{old} and not set up here",
            None,
        )
        for name, script in switches.not_setups(known)
    ]
