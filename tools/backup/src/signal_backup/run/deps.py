"""What a run works with, and opening the target the settings name."""

import logging
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from logging.handlers import RotatingFileHandler

from signal_backup.config import Settings, load_settings
from signal_backup.engine import Restic, install_engine, program_path
from signal_backup.errors import BackupError, TargetError
from signal_backup.parts import pc_id
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.target import Target, open_target

_LOG_BYTES = 1_000_000
NO_TARGET = "no backup target is set (run `backup target set folder <path>`)"


@dataclass(frozen=True)
class RunDeps:
    """Everything `run_backup` touches. `target` is None while none is set."""

    paths: BackupPaths
    settings: Settings
    restic: Restic
    target: Target | None
    clock: Callable[[], datetime]


def local_now() -> datetime:
    """Now, with this PC's offset."""
    return datetime.now().astimezone()


def open_restic(paths: BackupPaths) -> Restic:
    """The local repo with the stored key."""
    return Restic(program_path(paths, "restic"), paths.repo, paths.key_file)


def configured_target(
    paths: BackupPaths, settings: Settings, pc: str | None = None
) -> Target | None:
    """The settings' target for one PC (this one by default), or None if none is set.

    Raises:
        BackupError: Proton without its CLI, or no machine id.
    """
    if not settings.target_path:
        return None
    program = program_path(paths, "proton-drive")
    return open_target(
        settings.target_kind,
        settings.target_path,
        pc or pc_id(paths.home),
        program if program.is_file() else None,
    )


def pick_target(paths: BackupPaths, pc: str | None, command: str) -> tuple[Target, str, str]:
    """The target folder of the PC to READ from: `pc`, else this one if it has a backup there,
    else the only one that has. A run never writes through this.

    Args:
        command: The command being run, to say how to name a PC.

    Returns:
        The target, the PC's id, and words naming the other PCs' backups if one was picked
        over them, else "".

    Raises:
        BackupError: No target or no backup there, or it isn't clear which PC is meant.
    """
    settings = load_settings(paths)
    if settings.target_kind == "proton":
        install_engine(paths, "proton-drive")
    mine = configured_target(paths, settings)
    if mine is None:
        raise TargetError(NO_TARGET)
    hint = ""
    if pc is None:
        pc, hint = _choose_pc(paths, settings, mine, command)
    return configured_target(paths, settings, pc), pc, hint


def _choose_pc(
    paths: BackupPaths, settings: Settings, mine: Target, command: str
) -> tuple[str, str]:
    # `target set` makes this PC a folder before anything is in it, so `config` is what counts.
    backups = {
        key: name
        for key, name in mine.pcs().items()
        if configured_target(paths, settings, key).list("config")
    }
    if not backups:
        raise TargetError("the target holds no backup")
    here = pc_id(paths.home)
    only = next(iter(backups)) if len(backups) == 1 else None
    picked = here if here in backups else only
    start = f"uv run --project tools/backup --frozen backup {command}"
    others = "\n".join(
        f"  {start} --pc {key}   ({name})" for key, name in backups.items() if key != picked
    )
    if picked is None:
        raise TargetError(f"the target holds backups of several PCs; run one of:\n{others}")
    if not others:
        return picked, ""
    return picked, (
        f"Using the backup of PC {picked} ({backups[picked]}). The target holds others too; "
        f"for one of those, run:\n{others}"
    )


def require_deps(paths: BackupPaths) -> RunDeps:
    """The real dependencies of this checkout.

    Raises:
        BackupError: Bad settings, or the target can't be opened.
    """
    settings = load_settings(paths)
    target = configured_target(paths, settings)
    return RunDeps(paths, settings, open_restic(paths), target, local_now)


@contextmanager
def logged(paths: BackupPaths) -> Iterator[None]:
    """Send the tool's log, the target's warnings among it, to backup.log for the block.

    Raises:
        BackupError: The log couldn't be opened.
    """
    logger = logging.getLogger("signal_backup")
    if not paths.state_dir.is_dir():
        make_private_dir(paths.state_dir)
    try:
        handler = RotatingFileHandler(
            paths.log_file, maxBytes=_LOG_BYTES, backupCount=1, encoding="utf-8"
        )
    except OSError as error:
        raise BackupError(f"couldn't open backup.log: {error}") from error
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    try:
        yield
    finally:
        logger.removeHandler(handler)
        handler.close()
