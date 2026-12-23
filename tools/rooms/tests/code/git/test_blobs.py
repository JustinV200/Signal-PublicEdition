"""read_blobs: object bytes come through untouched, and a missing object fails."""

import subprocess

import pytest

from signal_rooms.code.git import GitError, read_blobs

BLOBS = [b"a\r\nb\x00c", b""]


def test_bytes_round_trip_and_missing_fails(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    oids = []
    for data in BLOBS:
        done = subprocess.run(
            ["git", "-C", str(tmp_path), "hash-object", "-w", "--stdin"],
            input=data,
            capture_output=True,
            check=True,
        )
        oids.append(done.stdout.decode().strip())
    with (tmp_path / "out").open("wb") as out:
        read_blobs(tmp_path, oids, out)
    expected = b"".join(
        f"{oid} blob {len(data)}\n".encode() + data + b"\n"
        for oid, data in zip(oids, BLOBS, strict=True)
    )
    assert (tmp_path / "out").read_bytes() == expected
    with (tmp_path / "out").open("wb") as out, pytest.raises(GitError):
        read_blobs(tmp_path, ["0" * 40], out)
