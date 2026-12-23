"""The key that opens a given repo, for `restore` and `adopt`: from a file, the stored one, or
typed in. Nothing is saved here.
"""

import getpass
import sys
from pathlib import Path

from signal_backup.engine import Restic
from signal_backup.errors import BackupError, WrongKey
from signal_backup.key import normalize_key
from signal_backup.paths import BackupPaths


def key_for(
    paths: BackupPaths,
    program: Path,
    repo: Path,
    given: str | None,
    folder: Path,
    hint: str = "",
) -> Path:
    """A key file that opens `repo`.

    Args:
        given: The `--key-file` path, if there is one; the stored key is then not tried.
        folder: A private temporary folder, for a key that isn't the stored one.
        hint: Added to the wrong-key error: where else the key may belong.

    Returns:
        The stored key file, or one in `folder`.

    Raises:
        WrongKey: The key given or typed doesn't open the repo.
        BackupError: There's no key to try, or restic failed.
    """
    if given:
        try:
            typed = Path(given).read_text(encoding="utf-8-sig")
        except (OSError, ValueError) as error:
            raise BackupError(f"the key file can't be read: {error}") from error
    elif paths.key_file.exists() and _opens(program, repo, paths.key_file):
        return paths.key_file
    elif sys.stdin and sys.stdin.isatty():
        typed = getpass.getpass("Backup key: ")
    else:
        raise BackupError("there's no key on this PC that opens that backup; give --key-file")
    key = normalize_key(typed)
    if key is None:
        raise BackupError("that isn't a whole key: it has 32 letters and digits")
    candidate = folder / "key"
    candidate.write_text(key, encoding="ascii")
    if not _opens(program, repo, candidate):
        raise WrongKey("\n".join(filter(None, ["that key doesn't open the backup", hint])))
    return candidate


def _opens(program: Path, repo: Path, key_file: Path) -> bool:
    try:
        Restic(program, repo, key_file).snapshots()
    except WrongKey:
        return False
    return True
