"""`backup restore`."""

import argparse

from signal_backup.paths import BackupPaths
from signal_backup.restore.job import Options, run_restore


def register(commands: argparse._SubParsersAction) -> None:
    """Add `restore` to the parser."""
    parser = commands.add_parser("restore", help="get files back")
    parser.add_argument("--snapshot", help="an id from `backup snapshots`; the newest by default")
    parser.add_argument("--part", action="append", default=[], help="only this part (repeatable)")
    parser.add_argument("--path", help="only this path inside the parts")
    parser.add_argument(
        "--in-place", action="store_true", help="add what is missing to the live folders"
    )
    parser.add_argument("--from", dest="source", choices=("local", "target"), default="local")
    parser.add_argument("--pc", help="which PC's folder on the target")
    parser.add_argument("--key-file", help="a file holding the key")
    parser.add_argument("--dry-run", action="store_true", help="only say what would happen")
    parser.set_defaults(run=_restore)


def _restore(paths: BackupPaths, args: argparse.Namespace) -> int:
    options = Options(
        snapshot=args.snapshot,
        parts=tuple(args.part),
        path=args.path,
        in_place=args.in_place,
        from_target=args.source == "target",
        pc=args.pc,
        key_file=args.key_file,
        dry_run=args.dry_run,
    )
    return run_restore(paths, options)
