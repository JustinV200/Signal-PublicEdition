"""The repo a restore reads, the local one or a fetched copy of the target's, and the key
that opens it. A key typed in or given as a file is used and never saved.
"""

import shutil
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path

from signal_backup.engine import Restic, install_engine, program_path
from signal_backup.errors import BackupError, LocalDamage, RestoreRefused
from signal_backup.paths import BackupPaths
from signal_backup.private import make_private_dir
from signal_backup.run import key_for, pick_target
from signal_backup.target import fetch_repo


@contextmanager
def open_source(
    paths: BackupPaths,
    *,
    from_target: bool,
    pc: str | None,
    key_file: str | None,
    keep: bool,
    say: Callable[[str], None] = print,
) -> Iterator[Restic]:
    """The repo to restore from. A fetched copy is checked first, and deleted after a block
    that worked unless `keep`.

    Raises:
        BackupError: No repo, no key that opens it, or it can't be fetched or checked.
    """
    program = program_path(paths, "restic")
    if not program.is_file():
        program = install_engine(paths, "restic")
    repo, fetched, hint = paths.repo, None, ""
    if from_target:
        target, chosen_pc, hint = pick_target(paths, pc, "restore --from target")
        if hint:
            say(hint)
        make_private_dir(paths.fetched_dir)
        repo = fetched = paths.fetched_dir / chosen_pc
        fetch_repo(target, fetched)
    elif not (repo / "config").exists():
        raise RestoreRefused("there's no local backup; use --from target")
    with tempfile.TemporaryDirectory(dir=paths.state_dir) as folder:
        key = key_for(paths, program, repo, key_file, Path(folder), hint)
        restic = Restic(program, repo, key)
        restic.unlock()
        if fetched:
            restic.check()
        try:
            yield restic
        except BackupError as error:
            # Only restic's own failures: a refusal, a lock or a wrong key say what to do.
            if fetched or type(error) not in (BackupError, LocalDamage):
                raise
            raise BackupError(
                f"{error}\nIf the local backup is damaged, `backup restore --from target` "
                "reads the copy off this PC instead."
            ) from error
    if fetched and not keep:
        shutil.rmtree(fetched)
