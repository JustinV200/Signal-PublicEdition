"""Tests for TokenStore: round trip on every secret backend, atomic owner-only writes, aliases.

The Linux path runs on any OS here: secrets.store.IS_WINDOWS is patched off, the keyring is
a fake and the fallback key file sits in a temp folder. DPAPI runs only on Windows.
"""

import base64
import getpass
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import keyring
import pytest
from keyring.backend import KeyringBackend
from keyring.backends import fail
from keyring.errors import InitError, KeyringLocked
from support.fakes import SECRET_REFRESH_TOKEN

from mail_tool.auth import AccountRecord, TokenStore
from mail_tool.auth.secrets import key_file
from mail_tool.auth.secrets import store as secret_store
from mail_tool.auth.secrets.linux_keyring import KEYRING_SERVICE, KEYRING_USERNAME
from mail_tool.errors import AccountError, MailError, ReauthRequired
from mail_tool.service.self_send import SELF_ADDRESS

is_windows = os.name == "nt"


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
    """Running but refusing (the unlock prompt was dismissed)."""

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
def linux_key_path(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Path]:
    """Force the Linux path with the fallback key file in a temp folder."""
    path = tmp_path.parent / f"{tmp_path.name}-keys" / "mail.key"
    monkeypatch.setattr(secret_store, "IS_WINDOWS", False)
    monkeypatch.setattr(key_file, "default_key_path", lambda: path)
    previous = keyring.get_keyring()
    yield path
    keyring.set_keyring(previous)


@pytest.fixture(params=["dpapi", "keyring", "key-file"])
def secrets_backend(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[str]:
    """Run a test over DPAPI (Windows only) and over both Linux key homes."""
    if request.param == "dpapi":
        if not is_windows:
            pytest.skip("DPAPI is Windows-only")
        yield "dpapi"
        return
    request.getfixturevalue("linux_key_path")  # forces the Linux path; restores the keyring after
    keyring.set_keyring(FakeKeyring() if request.param == "keyring" else fail.Keyring())
    yield request.param


def test_round_trip_keeps_the_token_encrypted_at_rest(tmp_path: Path, secrets_backend: str) -> None:
    store = TokenStore(tmp_path / "accounts")
    record = AccountRecord("personal", "owner@example.com", SECRET_REFRESH_TOKEN)

    store.save(record)

    on_disk = (tmp_path / "accounts" / "personal.bin").read_bytes()
    assert SECRET_REFRESH_TOKEN.encode() not in on_disk
    assert store.load("personal") == record
    assert store.find("Owner@Example.com") == record
    assert store.aliases() == ["personal"]
    assert SECRET_REFRESH_TOKEN not in repr(record)
    assert store.remove("personal") and store.aliases() == []


def test_replacing_an_account_is_atomic_and_stays_owner_only(
    tmp_path: Path, secrets_backend: str
) -> None:
    store = TokenStore(tmp_path)
    store.save(AccountRecord("alt", "old@example.com", "old-token"))

    store.save(AccountRecord("alt", SELF_ADDRESS, SECRET_REFRESH_TOKEN))

    assert store.load("alt").refresh_token == SECRET_REFRESH_TOKEN
    assert [p.name for p in tmp_path.iterdir()] == ["alt.bin"]  # no temp file left behind
    if not is_windows:
        assert (tmp_path / "alt.bin").stat().st_mode & 0o777 == 0o600
        return
    path = str(tmp_path / "alt.bin")
    acl = subprocess.run(["icacls", path], capture_output=True, text=True, check=True).stdout
    entries = [line.strip() for line in acl.replace(path, "").splitlines() if ":(" in line]
    # One explicit full-control entry for this user: nothing inherited from the folder.
    assert len(entries) == 1
    assert entries[0].lower().endswith(f"\\{getpass.getuser().lower()}:(f)")


def test_corrupt_blob_needs_reauth_and_bad_aliases_are_refused(tmp_path: Path) -> None:
    store = TokenStore(tmp_path)
    (tmp_path / "alt.bin").write_bytes(b"not an encrypted blob")

    with pytest.raises(ReauthRequired, match="re-run `mail add alt`"):
        store.load("alt")
    for bad in ("../escape", "a/b", "", "x" * 33):
        with pytest.raises(AccountError):
            store.load(bad)


def test_an_unreadable_keyring_is_never_written_and_the_key_file_is_used(
    tmp_path: Path, linux_key_path: Path
) -> None:
    fake = UnreadableKeyring()
    keyring.set_keyring(fake)
    store = TokenStore(tmp_path / "accounts")
    record = AccountRecord("alt", "a@gmail.com", SECRET_REFRESH_TOKEN)

    store.save(record)

    assert fake.passwords == {}  # a hidden key in there must not be overwritten
    assert linux_key_path.exists()
    assert store.load("alt") == record


def test_a_token_sealed_with_the_file_key_opens_when_the_keyring_holds_another(
    tmp_path: Path, linux_key_path: Path
) -> None:
    keyring.set_keyring(fail.Keyring())
    store = TokenStore(tmp_path)
    record = AccountRecord("alt", "a@gmail.com", "tok")
    store.save(record)
    other = FakeKeyring()
    other.set_password(
        KEYRING_SERVICE, KEYRING_USERNAME, base64.b64encode(key_file.random_key()).decode()
    )
    keyring.set_keyring(other)

    assert store.load("alt") == record


def test_secret_store_failures_show_their_own_message(tmp_path: Path, linux_key_path: Path) -> None:
    keyring.set_keyring(fail.Keyring())
    store = TokenStore(tmp_path)
    store.save(AccountRecord("alt", "a@gmail.com", "tok"))
    linux_key_path.unlink()  # the key vanished: nothing can open the blob
    keyring.set_keyring(FakeKeyring())

    with pytest.raises(ReauthRequired, match="No key yet"):
        store.load("alt")
    keyring.set_keyring(LockedKeyring())
    with pytest.raises(MailError, match="keyring refused"):
        store.save(AccountRecord("new", "b@gmail.com", "tok"))


@pytest.mark.parametrize(
    ("fails", "refused"),
    [("read", False), ("write", True), ("read-back", True)],
)
def test_raw_dbus_failures_never_orphan_a_key(
    tmp_path: Path, linux_key_path: Path, fails: str, refused: bool
) -> None:
    fake = DbusFailKeyring(fails)
    keyring.set_keyring(fake)
    store = TokenStore(tmp_path)
    record = AccountRecord("alt", "a@gmail.com", "tok")

    if refused:  # the write may have landed, so no second key is made
        with pytest.raises(MailError):
            store.save(record)
        assert not linux_key_path.exists()
        return
    store.save(record)  # unreachable on read: file key, keyring never written
    assert fake.passwords == {}
    assert store.load("alt") == record
