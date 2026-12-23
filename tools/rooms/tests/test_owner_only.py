"""Atomic writes survive a brief Windows sharing clash (a reader or virus scanner)."""

import os
import subprocess

import pytest

from signal_rooms import owner_only


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses a replace over an open file")
def test_replace_is_retried_then_gives_up_cleanly(tmp_path, monkeypatch):
    real_replace = os.replace
    clashes = [PermissionError("in use"), PermissionError("in use")]

    def flaky(source, target):
        if clashes:
            raise clashes.pop()
        real_replace(source, target)

    monkeypatch.setattr(owner_only, "RETRY_DELAYS_S", (0.0, 0.0, 0.0))
    monkeypatch.setattr(owner_only.os, "replace", flaky)
    path = tmp_path / "state.json"
    owner_only.write_text_atomic(path, "new", owner_only=False)
    assert owner_only.read_text(path) == "new" and not clashes

    clashes.extend(PermissionError("in use") for _ in range(4))  # one more than it tries
    with pytest.raises(PermissionError):
        owner_only.write_text_atomic(path, "newer", owner_only=False)
    assert owner_only.read_text(path) == "new" and list(tmp_path.iterdir()) == [path]


@pytest.mark.skipif(os.name != "nt", reason="only Windows runs icacls")
def test_a_hung_icacls_fails_the_write(tmp_path, monkeypatch):
    def hung(command, **options):
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(owner_only.subprocess, "run", hung)
    with pytest.raises(OSError):
        owner_only.write_json_atomic(tmp_path / "state.json", {})
    assert list(tmp_path.iterdir()) == []
