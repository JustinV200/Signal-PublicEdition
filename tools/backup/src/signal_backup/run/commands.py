"""The run's commands: run, init, target, adopt, status, check, snapshots."""

import argparse

from signal_backup.errors import BackupError
from signal_backup.paths import BackupPaths
from signal_backup.run.admin import adopt, report, setup
from signal_backup.run.deps import local_now, logged, require_deps
from signal_backup.run.job import exit_code, run_backup
from signal_backup.run.status import update_status


def register(commands: argparse._SubParsersAction) -> None:
    """Add this package's commands to the parser."""
    run = commands.add_parser("run", help="back up now")
    run.add_argument("--if-due", action="store_true", help="only if tonight's isn't done")
    run.set_defaults(run=_run)
    commands.add_parser("init", help="make the key and the local copy").set_defaults(run=setup.init)
    _register_target(commands)
    adopting = commands.add_parser("adopt", help="bring the target's copy back as the local one")
    adopting.add_argument("--key-file", help="a file holding your copy of the key")
    adopting.set_defaults(run=adopt.adopt)
    commands.add_parser("status", help="when it last worked").set_defaults(run=report.status)
    commands.add_parser("check", help="the health line setup reads").set_defaults(run=report.check)
    listing = commands.add_parser("snapshots", help="list the snapshots")
    listing.add_argument("--from", dest="source", choices=("local", "target"), default="local")
    listing.add_argument("--pc", help="which PC's folder on the target")
    listing.add_argument("--key-file", help="a file holding the key, for the target's list")
    listing.set_defaults(run=report.snapshots)


def _register_target(commands: argparse._SubParsersAction) -> None:
    target = commands.add_parser("target", help="where the off-PC copy goes")
    actions = target.add_subparsers(dest="action", required=True)
    choose = actions.add_parser("set", help="choose the target")
    choose.add_argument("kind", nargs="?", choices=("folder", "proton"), help="asked if left out")
    choose.add_argument("path", nargs="?", help="the folder, or the path in Proton Drive")
    choose.set_defaults(run=setup.set_target)
    actions.add_parser("sign-in", help="sign in to Proton Drive").set_defaults(run=setup.sign_in)


def _run(paths: BackupPaths, args: argparse.Namespace) -> int:
    try:
        deps = require_deps(paths)
    except BackupError as error:
        # The brief has to see this too, though no run started.
        update_status(paths, last_try_at=local_now().isoformat(), last_error=str(error))
        raise
    with logged(paths):
        outcome = run_backup(deps, args.if_due)
    print(outcome.words)
    return exit_code(outcome, args.if_due)
