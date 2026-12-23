"""Keeps the tests away from this user's real keyring on Linux (Windows' DPAPI stores nothing)."""

import os

import pytest


@pytest.fixture(autouse=True)
def no_real_keyring(tmp_path_factory, monkeypatch):
    """Off Windows: a throwaway HOME (so the key-file fallback writes there) and a keyring that
    always fails, so no test reads the real one or opens a password prompt."""
    if os.name == "nt":
        yield
        return
    import keyring
    from keyring.backends import fail

    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("home")))
    before = keyring.get_keyring()
    keyring.set_keyring(fail.Keyring())
    yield
    keyring.set_keyring(before)
