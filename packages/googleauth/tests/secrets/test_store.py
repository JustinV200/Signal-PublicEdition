"""Tests for the Linux secret store: round trip via keyring or key file, tampering, key safety.

The Linux path runs on any OS here: IS_WINDOWS is patched off, the keyring is a
fake backend and the fallback key file sits in a temp folder.
"""

import base64
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import InitError, KeyringLocked

from signal_googleauth import SecretStoreError, protect, unprotect
from signal_googleauth.secrets import key_file, linux_keyring, store

ENTROPY = b"signal/tests/v1"
# Version byte, a zero nonce and 32 bytes: the right shape, but no key exists to open it.
WELL_FORMED_BLOB = b"\x01" + bytes(12) + bytes(32)
posix_only = pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX-only")


class FakeKeyring(KeyringBackend):
    """An in-memory Secret Service."""

    priority = 1  # type: ignore[assignment]

    def __init__(self) -> None:
        super().__init__()
        self.passwords: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.passwords.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.passwords[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        self.passwords.pop((service, username), None)


class LockedKeyring(FakeKeyring):
    """A keyring that is running but refuses (e.g. the owner dismissed the unlock prompt)."""

    def get_password(self, service: str, username: str) -> str | None:
        raise KeyringLocked("locked")


class UnreadableKeyring(FakeKeyring):
    """Reads fail with InitError (e.g. a D-Bus timeout) but a write would succeed."""

    def get_password(self, service: str, username: str) -> str | None:
        raise InitError("Failed to create the collection: Prompt dismissed.")


class DbusFailKeyring(FakeKeyring):
    """Raw D-Bus failures that keyring doesn't wrap, on read, write or the read-back."""

    def __init__(self, fails: str) -> None:
        super().__init__()
        self.fails = fails
        self.reads = 0

    def get_password(self, service: str, username: str) -> str | None:
        self.reads += 1
        if self.fails == "read" or (self.fails == "read-back" and self.reads > 1):
            raise RuntimeError("org.freedesktop.DBus.Error.NoReply")
        return super().get_password(service, username)

    def set_password(self, service: str, username: str, password: str) -> None:
        if self.fails == "write":
            raise RuntimeError("org.freedesktop.DBus.Error.NoReply")
        super().set_password(service, username, password)


@pytest.fixture
def key_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Force the Linux path and point the fallback key file into tmp_path."""
    path = tmp_path / "signal" / "googleauth.key"
    monkeypatch.setattr(store, "IS_WINDOWS", False)
    monkeypatch.setattr(key_file, "default_key_path", lambda: path)
    previous = keyring.get_keyring()
    yield path
    keyring.set_keyring(previous)


@pytest.mark.parametrize("backend", [FakeKeyring, fail.Keyring], ids=["keyring", "key-file"])
def test_round_trip_through_each_key_home(key_path: Path, backend: type) -> None:
    keyring.set_keyring(backend())

    blob = protect(b"refresh-token", ENTROPY)

    assert b"refresh-token" not in blob
    assert unprotect(blob, ENTROPY) == b"refresh-token"
    assert protect(b"refresh-token", ENTROPY) != blob  # fresh nonce every time
    assert key_path.exists() == (backend is fail.Keyring)
    with pytest.raises(SecretStoreError):
        unprotect(blob, b"other-tool")  # entropy binds the blob to one tool


@pytest.mark.parametrize(
    "tamper",
    [
        lambda blob: blob[:5] + bytes([blob[5] ^ 1]) + blob[6:],  # nonce
        lambda blob: blob[:-20] + bytes([blob[-20] ^ 1]) + blob[-19:],  # ciphertext
        lambda blob: blob[:-1] + bytes([blob[-1] ^ 1]),  # tag
        lambda blob: b"\x02" + blob[1:],  # unknown format version
        lambda blob: blob[:20],  # truncated
    ],
    ids=["nonce", "ciphertext", "tag", "version", "truncated"],
)
def test_a_tampered_blob_is_refused(key_path: Path, tamper: Callable[[bytes], bytes]) -> None:
    keyring.set_keyring(FakeKeyring())
    blob = protect(b"refresh-token-" * 3, ENTROPY)

    with pytest.raises(SecretStoreError):
        unprotect(tamper(blob), ENTROPY)


@pytest.mark.parametrize(
    "other_key", [False, True], ids=["empty-keyring", "keyring-with-other-key"]
)
def test_a_keyring_appearing_later_keeps_file_sealed_tokens_and_gets_no_new_key(
    key_path: Path, other_key: bool
) -> None:
    keyring.set_keyring(fail.Keyring())
    blob = protect(b"secret", ENTROPY)
    fake = FakeKeyring()
    if other_key:
        fake.set_password(
            linux_keyring.KEYRING_SERVICE,
            linux_keyring.KEYRING_USERNAME,
            base64.b64encode(key_file.random_key()).decode("ascii"),
        )
    held = dict(fake.passwords)
    keyring.set_keyring(fake)

    later = protect(b"later", ENTROPY)

    assert fake.passwords == held  # no second key that would orphan the first
    assert unprotect(blob, ENTROPY) == b"secret"
    assert unprotect(later, ENTROPY) == b"later"


@pytest.mark.parametrize(
    ("backend", "call"),
    [
        (LockedKeyring, lambda: protect(b"secret", ENTROPY)),
        (FakeKeyring, lambda: unprotect(WELL_FORMED_BLOB, ENTROPY)),
        (fail.Keyring, lambda: unprotect(WELL_FORMED_BLOB, ENTROPY)),
    ],
    ids=["locked-keyring-protect", "empty-keyring-unprotect", "no-keyring-unprotect"],
)
def test_no_key_is_made_when_the_keyring_refuses_or_on_decrypt(
    key_path: Path, backend: type, call: Callable[[], bytes]
) -> None:
    fake = backend()
    keyring.set_keyring(fake)

    with pytest.raises(SecretStoreError):
        call()
    assert not key_path.exists()
    assert getattr(fake, "passwords", {}) == {}


@posix_only
def test_the_fallback_key_file_is_owner_only_and_a_loose_one_is_refused(key_path: Path) -> None:
    keyring.set_keyring(fail.Keyring())
    protect(b"secret", ENTROPY)

    assert key_path.stat().st_mode & 0o777 == 0o600
    assert key_path.parent.stat().st_mode & 0o777 == 0o700
    key_path.chmod(0o644)
    with pytest.raises(SecretStoreError):
        linux_keyring.linux_key()


def test_an_unreadable_keyring_is_never_written_and_the_key_file_is_used(key_path: Path) -> None:
    fake = UnreadableKeyring()
    keyring.set_keyring(fake)

    blob = protect(b"secret", ENTROPY)

    assert fake.passwords == {}  # a hidden key in there must not be overwritten
    assert key_path.exists()
    assert unprotect(blob, ENTROPY) == b"secret"


@pytest.mark.parametrize(
    ("fails", "refused"),
    [("read", False), ("write", True), ("read-back", True)],
)
def test_raw_dbus_failures_never_orphan_a_key(key_path: Path, fails: str, refused: bool) -> None:
    fake = DbusFailKeyring(fails)
    keyring.set_keyring(fake)

    if refused:  # the write may have landed, so no second key is made
        with pytest.raises(SecretStoreError):
            protect(b"secret", ENTROPY)
        assert not key_path.exists()
        return
    blob = protect(b"secret", ENTROPY)  # unreachable on read: file key, keyring never written
    assert fake.passwords == {}
    assert unprotect(blob, ENTROPY) == b"secret"
