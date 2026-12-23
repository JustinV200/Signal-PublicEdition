"""The job accounts' key: a 0600 file under ~/.local/share/signal/.

Copied from the browser tool's cookie_store/linux_key.py: tools stay standalone, so
the duplication is accepted. The file is refused if anyone but the owner could
read it.
"""

import os
import tempfile
from pathlib import Path

KEY_SIZE_BYTES = 32  # AES-256
OWNER_ONLY_DIR_MODE = 0o700
GROUP_OR_OTHER_BITS = 0o077
KEY_FILE_NAME = "jobhunt-accounts.key"


class SealError(Exception):
    """A password couldn't be sealed or opened. The words never hold the password."""


def default_key_path() -> Path:
    """Where the key lives: ~/.local/share/signal/jobhunt-accounts.key."""
    return Path.home() / ".local" / "share" / "signal" / KEY_FILE_NAME


def read_key(path: Path) -> bytes | None:
    """Read the key file, or None if there isn't one yet.

    Raises:
        SealError: Readable by others, owned by someone else, the wrong size, or unreadable.
    """
    try:
        key = path.read_bytes()
        _check_owner_only(path)
    except FileNotFoundError:
        return None
    except OSError as error:
        raise SealError(f"can't read the key file {path} ({error.strerror})") from None
    if len(key) != KEY_SIZE_BYTES:
        raise SealError(f"the key file {path} is corrupt (wrong size)")
    return key


def create_key(path: Path) -> bytes:
    """Make a new random key file, or return the one another process just made.

    Raises:
        SealError: The file couldn't be created or read back.
    """
    try:
        path.parent.mkdir(mode=OWNER_ONLY_DIR_MODE, parents=True, exist_ok=True)
        _write_new(path, os.urandom(KEY_SIZE_BYTES))
    except OSError as error:
        raise SealError(f"can't create the key file {path} ({error.strerror})") from None
    key = read_key(path)
    if key is None:
        raise SealError(f"the key file {path} vanished right after it was made")
    return key


def _write_new(path: Path, key: bytes) -> None:
    """Write `key` to `path` unless a key file already exists (then keep that one)."""
    # mkstemp creates the file 0600 on POSIX, before the key goes in. The hard link
    # puts it in place whole, so a reader never sees half a key.
    descriptor, temp_name = tempfile.mkstemp(dir=path.parent, prefix=".key.", suffix=".tmp")
    try:
        with os.fdopen(descriptor, "wb") as file:
            file.write(key)
            file.flush()
            os.fsync(file.fileno())
        os.link(temp_name, path)
    except FileExistsError:
        pass  # another process won the race; read_key picks up its key
    finally:
        os.unlink(temp_name)


def _check_owner_only(path: Path) -> None:
    """Refuse a key file other users could read or that another user owns (POSIX only)."""
    if os.name != "posix":
        return
    status = path.stat()
    if status.st_uid != os.getuid():
        raise SealError(f"the key file {path} isn't owned by this user; refusing it")
    if status.st_mode & GROUP_OR_OTHER_BITS:
        raise SealError(f"the key file {path} is readable by other users; run chmod 600 on it")
