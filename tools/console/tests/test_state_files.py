"""State files: secrets go only into locked files, and a failed JSON write keeps the old one."""

import os
import subprocess

import pytest

from signal_console.state_files import read_json, write_json, write_secret


@pytest.mark.skipif(os.name != "nt", reason="icacls is the Windows lock")
def test_secret_isnt_written_when_its_file_cant_be_locked(tmp_path, monkeypatch):
    secret_path = tmp_path / "local-key"
    real_run = subprocess.run

    def icacls_refusing_the_file(command, **kwargs):
        if command[1] == str(secret_path):
            return subprocess.CompletedProcess(command, 5, "", "Access is denied.")
        return real_run(command, **kwargs)

    monkeypatch.setattr(subprocess, "run", icacls_refusing_the_file)

    with pytest.raises(OSError, match="couldn't restrict"):
        write_secret(secret_path, "s3cret")
    assert "s3cret" not in secret_path.read_text(encoding="utf-8")


def test_a_failed_json_write_keeps_the_old_file(tmp_path, monkeypatch):
    path = tmp_path / "appearance.json"
    write_json(path, {"theme": "paper"})

    def refuse(source, target):
        raise OSError(28, "disk full")

    monkeypatch.setattr(os, "replace", refuse)

    with pytest.raises(OSError, match="disk full") as failure:
        write_json(path, {"theme": "nord"})
    assert failure.value.strerror == "disk full"  # what the pages show
    assert read_json(path) == {"theme": "paper"}
    assert [entry.name for entry in tmp_path.iterdir()] == [path.name]
