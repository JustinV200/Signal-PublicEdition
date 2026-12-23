"""`backup adopt`: make the target's copy the local repo, when that is lost or damaged.

It is also the way back after the whole state folder is lost: it takes the key from the
user's copy and keeps it once it has opened the fetched repo.
"""

import argparse
import os
import tempfile
from pathlib import Path

from signal_backup.config import load_settings
from signal_backup.engine import Restic, install_engine
from signal_backup.errors import BackupError
from signal_backup.key import normalize_key, save_key
from signal_backup.parts import pc_id
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.run.deps import NO_TARGET, configured_target, local_now, logged
from signal_backup.run.lock import try_lock
from signal_backup.run.openkey import key_for
from signal_backup.run.status import read_status, update_status
from signal_backup.target import fetch_repo


def adopt(paths: BackupPaths, args: argparse.Namespace) -> int:
    """Fetch the target's copy, prove a key opens it and it passes restic's check, and only
    then put it in the local repo's place. An existing repo is kept beside it.

    Raises:
        BackupError: Nothing local was changed; a finished download is kept for the next try.
    """
    settings = load_settings(paths)
    program = install_engine(paths, "restic")
    if settings.target_kind == "proton":
        install_engine(paths, "proton-drive")
    target = configured_target(paths, settings)
    if target is None:
        raise BackupError(NO_TARGET)
    make_private_dir(paths.state_dir)
    with logged(paths), try_lock(paths.lock_file) as is_mine:
        if not is_mine:
            raise BackupError("a backup or restore is running; try again when it's done")
        fetched = paths.fetched_dir / pc_id(paths.home)
        make_private_dir(paths.fetched_dir)
        fetch_repo(target, fetched)
        with tempfile.TemporaryDirectory(dir=paths.state_dir) as folder:
            key_file = key_for(paths, program, fetched, args.key_file, Path(folder))
            # A check that fails may only be a timeout; the next fetch re-reads what is damaged.
            Restic(program, fetched, key_file).check()
            _swap(paths, fetched, normalize_key(key_file.read_text(encoding="ascii")))
        if read_status(paths)["set_up_at"] is None:
            update_status(paths, set_up_at=local_now().isoformat(), target=target.label)
    print("The target's copy is the local backup now.")
    return 0


def _swap(paths: BackupPaths, fetched: Path, key: str) -> None:
    """Put `fetched` in the repo's place with the key that opens it. What was there stays,
    under a dated name, its own key beside it.
    """
    stamp = local_now().strftime("%Y%m%d-%H%M%S")
    try:
        stored = paths.key_file.read_text(encoding="ascii") if paths.key_file.exists() else None
        if stored is not None and normalize_key(stored) != key:
            os.replace(paths.key_file, paths.state_dir / f"key-old-{stamp}.txt")
        save_key(paths, key)
        if paths.repo.exists():
            os.rename(paths.repo, paths.state_dir / f"repo-old-{stamp}")
        # What run-state.json describes may not be in this repo.
        paths.run_state_file.unlink(missing_ok=True)
        os.rename(fetched, paths.repo)
    except (OSError, ValueError) as error:
        raise BackupError(f"couldn't put the fetched copy in place: {error}") from error
