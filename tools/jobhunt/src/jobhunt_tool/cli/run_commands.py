"""`jobhunt run`, `status`, `stop`, `runner take` and `install-schedule`.

run, stop and install-schedule are Linux only (Windows has the .ps1 scripts); status and
runner take work on both.
"""

import argparse
import json
import os
import sys
from argparse import Namespace

from signal_jsonstate import StateFileError

from jobhunt_tool import paths
from jobhunt_tool.errors import Refused
from jobhunt_tool.one_pc import take
from jobhunt_tool.run import do_run, read_status, stop_run
from jobhunt_tool.schedule import TaskError, install_schedule


def _linux_only() -> None:
    if sys.platform == "win32":
        raise Refused("on Windows use the .ps1 script")


def run_command(args: Namespace) -> int:
    """One run (or, by hand, ask systemd to start one)."""
    _linux_only()
    return do_run(args.dry_run)


def status_command(_args: Namespace) -> int:
    """Print the status line. Exit 1 when the last run failed or this PC can't run."""
    code, summary = read_status()
    print(json.dumps(summary))
    return code


def stop_command(_args: Namespace) -> int:
    """Stop the run that's going."""
    _linux_only()
    code, words = stop_run()
    print(json.dumps({"words": words, "fix": None, "command": None}))
    return code


def take_command(args: Namespace) -> int:
    """Make this PC the one that applies to jobs. Only the owner, at a terminal."""
    if os.environ.get("SIGNAL_AGENT_ID"):
        raise Refused("only you can do this: run it in your own terminal, not through an agent")
    if not sys.stdin.isatty():
        raise Refused("run this in your own terminal: it asks you to type a confirmation")
    try:
        print(take(paths.REPO_ROOT, paths.STATE_DIR, args.no_other_pc))
    except StateFileError as err:
        raise Refused(str(err)) from err
    return 0


def install_schedule_command(_args: Namespace) -> int:
    """Setup's schedule step on Linux."""
    _linux_only()
    try:
        print(install_schedule())
    except (TaskError, OSError) as err:
        raise Refused(f"the run couldn't be scheduled: {err}") from err
    return 0


def add_run_parsers(sub: argparse._SubParsersAction) -> None:
    """Add this module's commands to the `jobhunt` parser."""
    run = sub.add_parser("run", help="one job-application run (Linux)")
    run.add_argument("-DryRun", dest="dry_run", action="store_true")
    run.set_defaults(run=run_command)
    sub.add_parser("status", help="how the last run went").set_defaults(run=status_command)
    sub.add_parser("stop", help="stop the run (Linux)").set_defaults(run=stop_command)
    runner = sub.add_parser("runner", help="which PC applies to jobs")
    actions = runner.add_subparsers(dest="runner_action", required=True)
    claim = actions.add_parser("take", help="make this PC the one that applies")
    claim.add_argument("--no-other-pc", action="store_true")
    claim.set_defaults(run=take_command)
    schedule = sub.add_parser("install-schedule", help="register the scheduled run (Linux)")
    schedule.set_defaults(run=install_schedule_command)
