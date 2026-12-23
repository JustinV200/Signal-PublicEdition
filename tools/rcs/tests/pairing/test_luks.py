"""luks_state: only a disk that really sits on LUKS is "on"; anything doubtful is "unknown"."""

import json
import subprocess
from pathlib import Path

import pytest

from rcs_tool.pairing import luks


def _node(kind: str, fstype: str | None = "ext4", *children: dict) -> dict:
    node = {"name": kind, "type": kind, "fstype": fstype}
    if children:
        node["children"] = list(children)
    return node


DISK = _node("disk", None)
LUKS_PART = _node("part", "crypto_LUKS", DISK)
ON_LUKS = _node("crypt", "ext4", LUKS_PART)
PLAIN_PART = _node("part", "ext4", DISK)


def _mount(source: str = "/dev/sda2", fstype: str = "ext4") -> str:
    return json.dumps({"filesystems": [{"source": source, "fstype": fstype, "uuid": "abc"}]})


def _devices(*nodes: dict) -> str:
    return json.dumps({"blockdevices": list(nodes)})


@pytest.mark.parametrize(
    ("findmnt", "lsblk", "btrfs_devices", "state"),
    [
        (_mount("/dev/mapper/root"), _devices(ON_LUKS), 1, "on"),
        (_mount("/dev/mapper/vg"), _devices(_node("lvm", "ext4", ON_LUKS)), 1, "on"),
        (_mount(), _devices(PLAIN_PART), 1, "off"),
        (_mount("tmpfs", "tmpfs"), _devices(), 1, "unknown"),
        (_mount("/dev/mapper/v"), _devices(_node("crypt", "ext4", PLAIN_PART)), 1, "unknown"),
        (_mount("/dev/md0"), _devices(_node("raid1", "ext4", ON_LUKS, PLAIN_PART)), 1, "unknown"),
        (_mount("/dev/mapper/a", "btrfs"), _devices(ON_LUKS), 2, "unknown"),
        (_mount("/dev/loop0"), _devices(_node("loop", "ext4")), 1, "unknown"),
        (None, _devices(PLAIN_PART), 1, "unknown"),
        (_mount(), "not json", 1, "unknown"),
    ],
    ids=[
        "luks-partition",
        "lvm-on-luks",
        "plain-partition",
        "tmpfs",
        "crypt-not-luks",
        "raid-one-luks-leg",
        "two-device-btrfs",
        "loop-device",
        "findmnt-missing",
        "bad-json",
    ],
)
def test_luks_state(monkeypatch, tmp_path: Path, findmnt, lsblk, btrfs_devices, state) -> None:
    def fake_run(argv, **_kwargs):
        output = findmnt if argv[0] == "findmnt" else lsblk
        if output is None:
            raise FileNotFoundError(argv[0])
        return subprocess.CompletedProcess(argv, 0, stdout=output)

    for number in range(btrfs_devices):
        (tmp_path / "abc" / "devices" / f"sd{number}").mkdir(parents=True)
    monkeypatch.setattr(luks.subprocess, "run", fake_run)
    monkeypatch.setattr(luks, "_BTRFS_SYSFS", tmp_path)
    assert luks.luks_state(tmp_path / "not" / "made" / "yet") == state
