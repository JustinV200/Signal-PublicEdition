"""A download that doesn't match its pin never becomes a program."""

import pytest

from signal_backup.engine import install, install_engine
from signal_backup.errors import BackupError


def test_wrong_hash_is_refused_and_removed(paths, monkeypatch):
    monkeypatch.setattr(install, "_download", lambda url, into: into.write_bytes(b"not restic"))

    with pytest.raises(BackupError, match="pinned hash"):
        install_engine(paths, "restic")

    assert list(paths.bin_dir.iterdir()) == []
