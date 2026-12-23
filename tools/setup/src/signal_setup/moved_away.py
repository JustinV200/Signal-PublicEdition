"""The away check: is Signal switched off here because it's moving, or has moved, to another PC?

`fleet migrate` keeps tools/fleet/.state/away.json while that holds, and `setup` then refuses to
turn anything on. tools/sessions has its own copy (tools are standalone).
"""

import argparse
import json
from pathlib import Path

AWAY_FILE = Path("tools", "fleet", ".state", "away.json")
OFF = "Signal is off on this PC"
SENTENCES = {
    "moving": OFF + " while it moves to {other}. See `fleet status`.",
    "moved": OFF + ": it has moved to {other}. See `fleet status`.",
    "arriving": OFF + " until the move from {other} is finished. See `fleet status`.",
}
UNCLEAR = OFF + " because of a move to or from another PC. See `fleet status`."
# Commands that always turn something on or run a step.
_ALWAYS = ("ui", "step", "auto", "apply", "wire")


class MovedAwayError(Exception):
    """A command that would turn something on while Signal is off here. The message says why."""


def refuse_if_away(repo_root: Path) -> None:
    """Raise MovedAwayError, with away_words, while Signal is off in this checkout."""
    if words := away_words(repo_root):
        raise MovedAwayError(words)


def turns_something_on(args: argparse.Namespace) -> bool:
    """Whether this parsed `setup` command turns something on or runs a step."""
    if args.command == "active":
        return args.state == "on"
    if args.command == "autostart":
        return args.state in ("on", "set")
    if args.command == "config":
        return not args.list
    if args.command == "update":
        return not args.check
    return args.command in _ALWAYS


def away_words(repo_root: Path) -> str | None:
    """Why Signal is off in `repo_root`'s checkout, in words, or None when it isn't.

    A file that's there but can't be read counts as present: better off than on twice.
    """
    try:
        data = json.loads((repo_root / AWAY_FILE).read_text(encoding="utf-8"))
        sentence, other = SENTENCES[data["state"]], str(data["other"])
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError):
        return UNCLEAR
    return sentence.format(other=other) if other else UNCLEAR
