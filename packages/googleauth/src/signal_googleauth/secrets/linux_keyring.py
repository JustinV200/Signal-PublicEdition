"""find_keys / linux_key: look up, or find or make, the AES key that encrypts tokens on Linux.

The key lives in the Secret Service (gnome-keyring, KeePassXC) through
`keyring`. With no keyring reachable it falls back to a 0600 key file
(key_file.py). An existing key is reused wherever it was made, and decrypting
never makes a key. A keyring that can't be reached (no D-Bus, a timeout, a
closed KeePassXC database, no default collection) may still hold a key,
so it is never written to; the file key is used instead. Tokens sealed with a
keyring key won't open where the keyring can't be reached: give such services
the session bus.
"""

import base64
import binascii
from collections.abc import Iterator
from pathlib import Path

import keyring
from keyring.errors import InitError, KeyringError, NoKeyringError

from signal_googleauth.errors import SecretStoreError
from signal_googleauth.secrets import key_file

KEYRING_SERVICE = "signal"
KEYRING_USERNAME = "googleauth/aes-key/v1"


def find_keys(key_path: Path | None = None) -> Iterator[bytes]:
    """Yield every key that might open a blob, without ever making one (the decrypt path).

    Order: the keyring key, then the key file key. Lazy, so a bad key file is only
    touched if the keyring key didn't do the job.

    Args:
        key_path: The fallback key file; defaults to the tool's file in ~/.local/share/signal/.

    Yields:
        32-byte keys (none if neither place holds one).

    Raises:
        NoKeyringError: After the last key, when the keyring couldn't be reached (so the
            caller can say that, rather than "no key").
        SecretStoreError: The keyring failed (e.g. locked), or the key file is unsafe or corrupt.
    """
    unreachable = False
    try:
        stored = _read_keyring()
    except NoKeyringError:
        stored, unreachable = None, True
    if stored is not None:
        yield stored
    file_key = key_file.read_key(key_path or key_file.default_key_path())
    if file_key is not None:
        yield file_key
    if unreachable:
        raise NoKeyringError("The keyring can't be reached.")


def linux_key(key_path: Path | None = None) -> bytes:
    """Return the AES key, making one the first time (the encrypt path).

    Order: the keyring key, then the key file key, then a new key in the keyring,
    then (keyring not running) a new key file. If the keyring can't be read this
    call, it is never written to: a key may be in there that we just can't see.

    Args:
        key_path: The fallback key file; defaults to the tool's file in ~/.local/share/signal/.

    Returns:
        The 32-byte key.

    Raises:
        SecretStoreError: The keyring failed (e.g. locked), or the key file is unsafe or corrupt.
    """
    path = key_path or key_file.default_key_path()
    try:
        stored = _read_keyring()
    except NoKeyringError:  # keyring unreachable: never write to it this call
        return key_file.read_key(path) or key_file.create_key(path)
    if stored is not None:
        return stored
    file_key = key_file.read_key(path)
    if file_key is not None:
        return file_key
    try:
        return _create_in_keyring()
    except NoKeyringError:
        return key_file.create_key(path)


def _read_keyring() -> bytes | None:
    """The key stored in the keyring, or None. NoKeyringError means it can't be reached."""
    try:
        encoded = keyring.get_password(KEYRING_SERVICE, KEYRING_USERNAME)
    except NoKeyringError:
        raise
    except InitError:
        # Can't be reached (a D-Bus timeout, closed KeePassXC...); a key may still be in
        # there, so the callers never write to the keyring after this.
        raise NoKeyringError("The keyring can't be reached.") from None
    except KeyringError as error:
        # A locked or refusing keyring is not "no keyring": falling back would make a
        # second key and orphan the tokens sealed with the first.
        raise SecretStoreError(f"The keyring refused ({type(error).__name__}).") from None
    except Exception:
        # A raw D-Bus failure keyring doesn't wrap; the callers never write after this.
        raise NoKeyringError("The keyring can't be reached.") from None
    if encoded is None:
        return None
    try:
        key = base64.b64decode(encoded, validate=True)
    except (binascii.Error, ValueError):
        key = b""
    if len(key) != key_file.KEY_SIZE_BYTES:
        raise SecretStoreError("The key in the keyring is corrupt (wrong size).")
    return key


def _create_in_keyring() -> bytes:
    """Store a new random key in the keyring and return what it now holds.

    NoKeyringError means the keyring can't be reached, so nothing was written (the
    caller falls back to the file).
    """
    new_key = base64.b64encode(key_file.random_key()).decode("ascii")
    try:
        keyring.set_password(KEYRING_SERVICE, KEYRING_USERNAME, new_key)
    except NoKeyringError:
        raise
    except InitError:
        # Can't be reached (a D-Bus timeout, closed KeePassXC...); a key may still be in
        # there, so the callers never write to the keyring after this.
        raise NoKeyringError("The keyring can't be reached.") from None
    except KeyringError as error:
        raise SecretStoreError(f"The keyring refused ({type(error).__name__}).") from None
    except Exception:
        # A raw D-Bus failure: the write may have landed, so don't fall back to a second key.
        raise SecretStoreError("The keyring failed while saving the new key.") from None
    # shortcut: two first runs at once can still both write; reading back narrows the race
    # to the gap between their writes. Upgrade to a lock if tools start in parallel on Linux.
    try:
        stored = _read_keyring()
    except NoKeyringError:
        stored = None  # it went away right after the write; don't fall through to a second key
    if stored is None:
        raise SecretStoreError("The keyring didn't keep the new key.")
    return stored
