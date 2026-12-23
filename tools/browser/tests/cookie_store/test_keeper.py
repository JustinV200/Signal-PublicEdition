"""CookieKeeper with a fake browser context: the save/restore round trip and corrupt files.

The real seal (DPAPI, or on Linux a key file that conftest keeps in tmp_path);
the file lives in tmp_path.
"""

import json
import logging
import os
import subprocess
import sys

import pytest

from browser_tool.cookie_store import (
    DPAPI_ENTROPY,
    CookieKeeper,
    CookieMode,
    linux_key,
    secret_file,
)
from browser_tool.cookie_store.errors import SealError
from browser_tool.cookie_store.sealing import protect
from browser_tool.policy import HostPolicy

NOW = 1_800_000_000.0
SECRET = "s3cret-cookie-value"
# The loading browser's policy: a checker-style allowlist.
POLICY = HostPolicy.from_strings(["classroom.google.com", "*.duosecurity.com"], [])


def _cookie(name: str, domain: str, expires: float = -1, **extra) -> dict:
    """A cookie as BrowserContext.cookies() reports it."""
    return {
        "name": name,
        "value": SECRET,
        "domain": domain,
        "path": "/",
        "expires": expires,
        "httpOnly": True,
        "secure": True,
        "sameSite": "Lax",
        **extra,
    }


SAVED = [
    _cookie("session_exact", "classroom.google.com"),
    _cookie("persistent_parent", ".google.com", NOW + 3600),
    _cookie("persistent_under_wildcard", ".duosecurity.com", NOW + 3600),
    _cookie("expired", ".google.com", NOW - 1),
    _cookie("other_host", ".example.com", NOW + 3600),
    _cookie("session_other_google_host", "mail.google.com"),
    _cookie("partitioned", "classroom.google.com", partitionKey="https://x.com"),
]


class FakeContext:
    """The two BrowserContext calls CookieKeeper makes."""

    def __init__(self, cookies: list[dict] | None = None):
        self._cookies = cookies or []
        self.added: list[dict] = []

    async def cookies(self) -> list[dict]:
        return self._cookies

    async def add_cookies(self, cookies: list[dict]) -> None:
        self.added.extend(cookies)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        # The checker: every unexpired cookie its own allowlist would be sent.
        (CookieMode.BORROW, {"session_exact", "persistent_parent", "persistent_under_wildcard"}),
        # The desktop: its profile keeps persistent cookies, so only session ones come back.
        (CookieMode.OWN, {"session_exact"}),
    ],
    ids=["borrow", "own"],
)
async def test_saved_cookies_come_back_unexpired_and_only_for_allowed_hosts(
    tmp_path, mode, expected
):
    path = tmp_path / ".state" / "cookies.bin"
    await CookieKeeper(path, POLICY, CookieMode.OWN, clock=lambda: NOW).save(FakeContext(SAVED))
    assert SECRET.encode() not in path.read_bytes()  # encrypted at rest

    browser = FakeContext()
    await CookieKeeper(path, POLICY, mode, clock=lambda: NOW).restore(browser)

    assert {cookie["name"] for cookie in browser.added} == expected
    assert all("partitionKey" not in cookie for cookie in browser.added)


@pytest.mark.asyncio
async def test_borrowing_never_writes_the_file(tmp_path):
    path = tmp_path / "cookies.bin"
    await CookieKeeper(path, POLICY, CookieMode.BORROW).save(FakeContext(SAVED))
    assert not path.exists()


def _sealed(document: object, entropy: bytes = DPAPI_ENTROPY) -> bytes:
    return protect(json.dumps(document).encode(), entropy)


# Built inside the test: sealing at import would make a real key file on Linux.
UNUSABLE_BLOBS = {
    "garbage": lambda: b"not a dpapi blob",
    "not-json": lambda: protect(b"{not json", DPAPI_ENTROPY),
    "bad-shape": lambda: _sealed({"version": 1, "cookies": [{"name": SECRET}]}),
    # A blob of this user made for something else (other entropy).
    "wrong-entropy": lambda: _sealed({"version": 1, "cookies": SAVED}, b"other-use"),
}


@pytest.mark.asyncio
@pytest.mark.parametrize("make_blob", UNUSABLE_BLOBS.values(), ids=UNUSABLE_BLOBS.keys())
async def test_an_unusable_file_is_ignored_with_a_log_line_by_type_only(
    tmp_path, caplog, make_blob
):
    path = tmp_path / "cookies.bin"
    path.write_bytes(make_blob())
    browser = FakeContext()

    with caplog.at_level(logging.INFO):
        await CookieKeeper(path, POLICY, CookieMode.BORROW).restore(browser)

    assert browser.added == []
    assert "ignoring the saved cookies file" in caplog.text
    assert SECRET not in caplog.text


def _refusing_icacls(command, **_kwargs):
    """icacls that runs and refuses (non-zero exit)."""
    return subprocess.CompletedProcess(command, 5, stdout="", stderr="Access is denied.")


@pytest.mark.skipif(sys.platform != "win32", reason="icacls")
@pytest.mark.asyncio
@pytest.mark.parametrize("is_missing", [True, False], ids=["missing-command", "non-zero-exit"])
async def test_a_failed_owner_only_acl_saves_nothing(tmp_path, monkeypatch, caplog, is_missing):
    if is_missing:
        monkeypatch.setattr(secret_file, "ICACLS", "no-such-icacls-command")
    else:
        monkeypatch.setattr(secret_file.subprocess, "run", _refusing_icacls)
    path = tmp_path / "cookies.bin"
    path.write_bytes(b"previous save")

    with caplog.at_level(logging.WARNING):
        await CookieKeeper(path, POLICY, CookieMode.OWN).save(FakeContext(SAVED))

    assert "cookies weren't saved" in caplog.text
    assert path.read_bytes() == b"previous save"
    assert list(tmp_path.glob(".cookies.*.tmp")) == []


posix_only = pytest.mark.skipif(sys.platform == "win32", reason="the Linux key file")


@posix_only
@pytest.mark.asyncio
async def test_the_cookie_file_and_its_key_are_owner_only(tmp_path):
    path = tmp_path / ".state" / "cookies.bin"
    await CookieKeeper(path, POLICY, CookieMode.OWN).save(FakeContext(SAVED))
    modes = [file.stat().st_mode & 0o777 for file in (path, linux_key.default_key_path())]
    assert modes == [0o600, 0o600]


@posix_only
@pytest.mark.asyncio
async def test_borrowing_never_makes_a_key_and_another_key_opens_nothing(tmp_path):
    path = tmp_path / "cookies.bin"
    path.write_bytes(b"\x01" + bytes(40))
    browser = FakeContext()
    keeper = CookieKeeper(path, POLICY, CookieMode.BORROW, clock=lambda: NOW)
    await keeper.restore(browser)
    assert not linux_key.default_key_path().exists()

    await CookieKeeper(path, POLICY, CookieMode.OWN).save(FakeContext(SAVED))
    linux_key.default_key_path().write_bytes(bytes(32))
    await keeper.restore(browser)
    assert browser.added == []


@posix_only
@pytest.mark.parametrize(("mode", "is_other_user"), [(0o644, False), (0o600, True)])
def test_a_key_file_others_could_have_touched_is_refused(
    tmp_path, monkeypatch, mode, is_other_user
):
    path = tmp_path / "key"
    linux_key.create_key(path)
    path.chmod(mode)
    if is_other_user:
        owner = os.getuid()
        monkeypatch.setattr(os, "getuid", lambda: owner + 1)
    with pytest.raises(SealError):
        linux_key.read_key(path)
