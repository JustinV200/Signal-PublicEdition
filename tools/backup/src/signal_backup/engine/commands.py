"""`backup engine install`: fetch restic, and the Proton CLI when Proton is the target."""

import argparse

from signal_backup.config import load_settings
from signal_backup.engine.install import install_engine
from signal_backup.paths import BackupPaths


def register(commands: argparse._SubParsersAction) -> None:
    """Add `engine install` to the parser."""
    parser = commands.add_parser("engine", help="the programs the backup runs")
    actions = parser.add_subparsers(dest="action", required=True)
    install = actions.add_parser("install", help="download the pinned versions")
    install.set_defaults(run=_install)


def _install(paths: BackupPaths, args: argparse.Namespace) -> int:
    names = ["restic"]
    if load_settings(paths).target_kind == "proton":
        names.append("proton-drive")
    for name in names:
        print(f"{name}: {install_engine(paths, name)}")
    return 0
