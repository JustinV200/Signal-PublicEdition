"""The fallback home of the Linux AES key: a 0600 file under ~/.local/share/signal/.

Used by linux_keyring.py only when no Secret Service (keyring) is running, e.g.
on a headless box. The file is as safe as the owner's home folder, which is
weaker than the keyring, so it is refused if anyone but the owner could read it.
"""

import os
import tempfile
from pathlib import Path

from signal_googleauth.errors import SecretStoreError

KEY_SIZE_BYTES = 32  # AES-256
OWNER_ONLY_FILE_MODE = 0o600
OWNER_ONLY_DIR_MODE = 0o700
GROUP_OR_OTHER_BITS = 0o077
KEY_FILE_NAME = "googleauth.key"


def default_key_path() -> Path:
    """Where the fallback key lives: ~/.local/share/signal/googleauth.key."""
    return Path.home() / ".local" / "share" / "signal" / KEY_FILE_NAME


def random_key() -> bytes:
    """A new random AES-256 key from the OS CSPRNG."""
    return os.urandom(KEY_SIZE_BYTES)


def read_key(path: Path) -> bytes | None:
    """Read the key file, or None if there isn't one yet.

    Args:
        path: The key file.

    Returns:
        The 32-byte key, or None when the file doesn't exist.

    Raises:
        SecretStoreError: Readable by others, owned by someone else, the wrong size, or unreadable.
    """
    try:
        key = path.read_bytes()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise SecretStoreError(f"Can't read the key file {path} ({error.strerror}).") from None
    _check_owner_only(path)
    if len(key) != KEY_SIZE_BYTES:
        raise SecretStoreError(f"The key file {path} is corrupt (wrong size).")
    return key


def create_key(path: Path) -> bytes:
    """Make a new random key file, or return the one another process just made.

    The key is written to a 0600 temp file first and then hard-linked into place,
    so a reader never sees half a key and two first runs can't overwrite each other.

    Args:
        path: The key file.

    Returns:
        The key now stored at `path`.

    Raises:
        SecretStoreError: The file couldn't be created or read back.
    """
    try:
        path.parent.mkdir(mode=OWNER_ONLY_DIR_MODE, parents=True, exist_ok=True)
        _write_new(path, random_key())
    except OSError as error:
        raise SecretStoreError(f"Can't create the key file {path} ({error.strerror}).") from None
    key = read_key(path)
    if key is None:
        raise SecretStoreError(f"The key file {path} vanished right after it was made.")
    return key


def _write_new(path: Path, key: bytes) -> None:
    """Write `key` to `path` unless a key file already exists (then keep that one)."""
    # mkstemp creates the file 0600 on POSIX, before the key goes in.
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
        return  # Windows uses DPAPI; this fallback never runs there outside tests
    status = path.stat()
    if status.st_uid != os.getuid():
        raise SecretStoreError(f"The key file {path} isn't owned by this user; refusing it.")
    if status.st_mode & GROUP_OR_OTHER_BITS:
        raise SecretStoreError(
            f"The key file {path} is readable by other users; run `chmod 600 {path}`."
        )
