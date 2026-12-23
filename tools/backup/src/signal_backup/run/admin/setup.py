"""`backup init`, `target set` and `target sign-in`."""

import argparse
import dataclasses
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from signal_backup import proc
from signal_backup.config import load_settings
from signal_backup.engine import install_engine
from signal_backup.errors import BackupError, TargetError
from signal_backup.key import ensure_key
from signal_backup.parts import find_parts, pc_id
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.run.admin.settings_file import save_target
from signal_backup.run.deps import configured_target, local_now, open_restic
from signal_backup.run.lock import try_lock
from signal_backup.run.status import read_status, update_status, write_durably
from signal_backup.target import Target, open_target

_EXAMPLE = Path(__file__).resolve().parents[4] / "backup.example.toml"
_PROTON_ROOT = "/my-files"
_NO_TERMINAL = 2
_LIST_TIMEOUT_S = 300.0


def init(paths: BackupPaths, args: argparse.Namespace) -> int:
    """Install the engine and make what's missing. Nothing that's there changes."""
    settings = load_settings(paths)
    install_engine(paths, "restic")
    if settings.target_kind == "proton":
        install_engine(paths, "proton-drive")
    make_private_dir(paths.state_dir)
    with try_lock(paths.lock_file) as is_mine:
        _require_mine(is_mine)
        if not paths.settings_file.exists():
            shutil.copyfile(_EXAMPLE, paths.settings_file)
        _make_key_and_repo(paths)
        if read_status(paths)["set_up_at"] is None:
            update_status(paths, set_up_at=local_now().isoformat())
    print("Ready. Choose where the copy goes with `backup target set`, then copy the key off")
    print("this PC with `backup key show`.")
    return 0


def _require_mine(is_mine: bool) -> None:
    if not is_mine:
        raise BackupError("a backup or restore is running; try again when it's done")


def _make_key_and_repo(paths: BackupPaths) -> None:
    """Only when there is neither: a key without its repo, or the reverse, is the user's call."""
    has_key, has_repo = paths.key_file.exists(), (paths.repo / "config").exists()
    if has_key and has_repo:
        return
    if has_key:
        raise BackupError(
            "there's a key but no local backup, so this isn't set up: `backup adopt` brings it "
            "back from the target"
        )
    if not has_repo:
        _refuse_beside_a_backup(paths)
    ensure_key(paths)  # raises if there's a repo
    try:
        open_restic(paths).init()
    except BackupError:
        paths.key_file.unlink()  # it opens nothing, and would stop the next try
        raise


def _refuse_beside_a_backup(paths: BackupPaths) -> None:
    """After the state folder is lost, a new repo would start beside the old one on the target.

    Raises:
        BackupError: The target holds this PC's backup, or can't be looked at.
    """
    target = configured_target(paths, load_settings(paths))
    if target is None:
        return
    try:
        holds = _holds_backup(target, pc_id(paths.home))
    except TargetError as error:
        raise BackupError(
            f"can't see whether the target already holds this PC's backup, so none was made: "
            f"{error}"
        ) from error
    if holds:
        raise BackupError(
            f"{target.label} already holds this PC's backup: run `backup adopt` (it asks for "
            "your copy of the key) instead of starting a new one beside it"
        )


def _holds_backup(target: Target, pc: str) -> bool:
    return pc in target.pcs() and bool(target.list("config"))


def set_target(paths: BackupPaths, args: argparse.Namespace) -> int:
    """Check the target, make its folders and save it. It holds nothing yet, so says status."""
    kind, path = args.kind, args.path
    if kind is None:
        if not _has_terminal():
            print("run this yourself in a terminal: backup target set", file=sys.stderr)
            return _NO_TERMINAL
        kind, path = _ask_target()
    path = path or (_PROTON_ROOT if kind == "proton" else "")
    if kind == "folder" and not Path(path).is_absolute():
        raise BackupError("give the folder's full path")
    if kind == "proton" and not path.startswith("/"):
        raise BackupError(f'a path in Proton Drive starts with "/", as "{_PROTON_ROOT}"')
    settings = load_settings(paths)
    settings = dataclasses.replace(settings, target_kind=kind, target_path=path)
    find_parts(paths, settings)  # refuses a folder that overlaps what's backed up
    program = None
    if kind == "proton":
        program = install_engine(paths, "proton-drive")
        if _has_terminal() and not _can_list(program):
            _sign_in(program)
    make_private_dir(paths.state_dir)
    with try_lock(paths.lock_file) as is_mine:
        _require_mine(is_mine)
        target = open_target(kind, path, pc_id(paths.home), program)
        target.prepare(platform.node())
        is_new_repo = not any((paths.repo / "snapshots").glob("*"))
        if is_new_repo and _holds_backup(target, pc_id(paths.home)):
            print("This target already holds a backup from this PC, and the local one is empty.")
            print("To carry on with that history, run `backup adopt`.")
        # Status first: if the next write fails, we claim too little rather than too much.
        update_status(
            paths,
            set_up_at=local_now().isoformat(),
            last_good_at=None,
            last_partial_at=None,
            last_error="",
            target=target.label,
        )
        write_durably(paths.readback_file, {})
        save_target(paths, kind, path)
    print(f"Backups go to {target.label} from now on.")
    return 0


def _has_terminal() -> bool:
    streams = (sys.stdin, sys.stdout)
    return all(stream is not None and stream.isatty() for stream in streams)


def _ask_target() -> tuple[str, str | None]:
    """(kind, path) as typed: a folder's full path, or "proton"."""
    answer = input(
        "Where should the copy go? Type the full path of a folder on another drive, or `proton` "
        "for Proton Drive: "
    ).strip()
    if answer.casefold() == "proton":
        return "proton", None
    return "folder", answer.strip("\"'")  # a pasted path often comes quoted


def sign_in(paths: BackupPaths, args: argparse.Namespace) -> int:
    """Start the Proton CLI's own sign-in in this terminal, then check it can list."""
    if not _has_terminal():
        print("run this yourself in a terminal", file=sys.stderr)
        return _NO_TERMINAL
    _sign_in(install_engine(paths, "proton-drive"))
    print("Signed in to Proton Drive.")
    return 0


def _sign_in(program: Path) -> None:
    # Not through proc: the sign-in talks to the person at this terminal.
    if subprocess.run([str(program), "auth", "login"], check=False).returncode != 0:
        raise BackupError("the sign-in didn't finish")
    if not _can_list(program):
        raise BackupError("signed in, but Proton Drive can't be listed")


def _can_list(program: Path) -> bool:
    command = [str(program), "filesystem", "list", _PROTON_ROOT, "--json"]
    return proc.run_program(command, timeout_s=_LIST_TIMEOUT_S).code == 0
