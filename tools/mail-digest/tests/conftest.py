"""Shared fixtures for the mail-digest tests."""

import sys

import pytest

from mail_digest.mailbox import accounts, triage
from mail_digest.models import pick

if sys.platform == "win32":
    import _winapi


@pytest.fixture
def lock_file():
    """lock_file(path) makes path unreadable until the test ends.

    On Windows it's opened with no sharing; on Linux its mode is cleared.
    """
    handles, paths = [], []

    def lock(path):
        if sys.platform == "win32":
            handles.append(
                _winapi.CreateFile(
                    str(path), _winapi.GENERIC_READ, 0, 0, _winapi.OPEN_EXISTING, 0, 0
                )
            )
        else:
            path.chmod(0)
            paths.append(path)

    yield lock
    for handle in handles:
        _winapi.CloseHandle(handle)
    for path in paths:
        if path.exists():
            path.chmod(0o600)


@pytest.fixture(autouse=True)
def no_model_settings(monkeypatch, tmp_path) -> None:
    """Never read the owner's real model ceiling or mail-digest.toml."""
    monkeypatch.setattr(pick, "CEILING_FILE", None)
    monkeypatch.setattr(pick, "MODELS_PATH", tmp_path / "missing-mail-digest.toml")
    monkeypatch.setattr(triage, "MODELS_PATH", tmp_path / "missing-mail-digest.toml")
    monkeypatch.setattr(accounts, "MODELS_PATH", tmp_path / "missing-mail-digest.toml")
