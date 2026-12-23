"""`backup key show|enter`: copy the key off this PC, or type it back in. Terminal only."""

import argparse
import getpass
import os
import sys
import tempfile
from pathlib import Path

from signal_jsonstate import StateFileError, read_json_object, state_lock, write_json_atomic

from signal_backup.engine import Restic, program_path
from signal_backup.errors import BackupError, WrongKey
from signal_backup.key.store import format_key, normalize_key, read_key, save_key
from signal_backup.paths import BackupPaths

_NO_TERMINAL = 2


def register(commands: argparse._SubParsersAction) -> None:
    """Add `key show` and `key enter` to the parser."""
    parser = commands.add_parser("key", help="the key that opens the backup")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("show", help="show it, and check your copy").set_defaults(run=_show)
    actions.add_parser("enter", help="type your copy back in").set_defaults(run=_enter)


def _has_terminal() -> bool:
    streams = (sys.stdin, sys.stdout)
    return all(stream is not None and stream.isatty() for stream in streams)


def _clear() -> None:
    os.system("cls" if os.name == "nt" else "clear")


def _show(paths: BackupPaths, args: argparse.Namespace) -> int:
    if not _has_terminal():
        print("run this yourself in a terminal", file=sys.stderr)
        return _NO_TERMINAL
    key = read_key(paths)
    print(f"Your backup key:\n\n    {format_key(key)}\n")
    print("Keep a copy off this PC: in a password manager on your phone, or on paper.")
    print("If this PC dies without one, nobody can open the backup.\n")
    input("Press Enter once you have it; the screen is then cleared. ")
    _clear()
    typed = input("Type the whole key back from your copy: ")
    _clear()
    if normalize_key(typed) != key:
        print("That doesn't match. Run `backup key show` again.")
        return 1
    _mark_copied(paths)
    print("It matches.")
    return 0


def _mark_copied(paths: BackupPaths) -> None:
    """Set key_copied in status.json, which stops the brief asking."""
    try:
        with state_lock(paths.status_lock):
            status = read_json_object(paths.status_file)
            if not status:
                raise BackupError("there's no backup status yet; run `backup init` first")
            write_json_atomic(paths.status_file, {**status, "key_copied": True})
    except StateFileError as error:
        raise BackupError(f"couldn't record that you have a copy: {error}") from error


def _enter(paths: BackupPaths, args: argparse.Namespace) -> int:
    if not _has_terminal():
        print("run this yourself in a terminal", file=sys.stderr)
        return _NO_TERMINAL
    key = normalize_key(getpass.getpass("Backup key: "))
    if key is None:
        print("That isn't a whole key: it has 32 letters and digits.")
        return 1
    if not _opens_repo(paths, key):
        print("That key doesn't open the backup. Nothing was saved.")
        return 1
    save_key(paths, key)
    print("Saved.")
    return 0


def _opens_repo(paths: BackupPaths, key: str) -> bool:
    if not (paths.repo / "config").exists():
        raise BackupError(
            "there's no local backup to check the key against: "
            "run ``backup adopt``, which asks for it"
        )
    program = program_path(paths, "restic")
    if not program.is_file():
        raise BackupError("restic isn't installed; run `backup engine install`")
    with tempfile.TemporaryDirectory(dir=paths.state_dir) as folder:
        candidate = Path(folder) / "key"
        candidate.write_text(key, encoding="ascii")
        try:
            Restic(program, paths.repo, candidate).snapshots()
        except WrongKey:
            return False
    return True
