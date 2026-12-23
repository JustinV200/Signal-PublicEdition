"""`console skills propose <folder> [--name N] [--replace]`: submit a drafted skill folder.

It goes to the running console (`/api/local/skills/propose`) and waits under Not
approved in Settings > Skills until the user approves it in the desktop dialog. The
make-skill skill runs it. It never installs anything.
"""

import argparse
from pathlib import Path

from signal_console.local_api import (
    SKILLS_PROPOSE_PATH,
    ConsoleNotRunningError,
    post_local,
    refusal_words,
)
from signal_console.paths import STATE_DIR

PROPOSE_TIMEOUT_S = 60.0  # the import checks names with the sessions daemon


def add_skills_parser(commands: argparse._SubParsersAction) -> None:
    """Register `console skills propose` on the top-level subparsers."""
    skills = commands.add_parser("skills", help="submit a drafted skill for approval")
    actions = skills.add_subparsers(required=True, metavar="action")
    propose = actions.add_parser("propose", help="send a skill folder to Settings > Skills")
    propose.add_argument("folder", help="the drafted skill's folder (holds SKILL.md)")
    propose.add_argument("--name", help="import it under this name")
    propose.add_argument(
        "--replace",
        action="store_true",
        help="replace your own skill of that name, or the one already waiting",
    )
    propose.set_defaults(run=_run_propose)


def _run_propose(args: argparse.Namespace) -> int:
    # absolute(), never resolve(): a folder that is a link must reach the server as a link.
    body: dict[str, object] = {"folder": str(Path(args.folder).expanduser().absolute())}
    if args.name:
        body["name"] = args.name
    if args.replace:
        body["replace"] = True
    try:
        summary = post_local(STATE_DIR, SKILLS_PROPOSE_PATH, body, PROPOSE_TIMEOUT_S)
    except ConsoleNotRunningError as error:
        raise RuntimeError(f"{error}; start it with console open, then try again") from error
    except OSError as error:
        raise RuntimeError(refusal_words(error)) from error
    print(
        f"Submitted '{summary['name']}' ({summary['fileCount']} files). It's waiting under "
        "Not approved in Settings > Skills: review it there and click Approve, then Allow "
        "in the desktop dialog."
    )
    if summary.get("replaces"):
        print("Approving it replaces your installed skill of the same name.")
    return 0
