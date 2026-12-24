"""TailscaleNet against made-up answers (no real `tailscale` runs), and its served child."""

import ast
import ctypes
import http.client
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

from signal_fleet.errors import FleetError, Refused
from signal_fleet.link import PeerPc, TailscaleNet, tailscale
from signal_fleet.proc import Done

SRC = Path(__file__).parents[2] / "src"


def answering(monkeypatch, **answers):
    def run(argv, **kwargs):
        return Done(0, json.dumps(answers[argv[1]]).encode(), "")

    monkeypatch.setattr(tailscale, "run_program", run)


def pc(name, user=1, os_name="linux", **extra):
    return {
        "HostName": name,
        "DNSName": f"{name}.tail.test.",
        "UserID": user,
        "TailscaleIPs": ["100.0.0.1"],
        "OS": os_name,
        "Online": True,
        "ID": f"id-{name}",
        **extra,
    }


def test_only_own_untagged_pcs_are_offered(monkeypatch):
    peers = [
        pc("desk"),
        pc("friend", user=2),
        pc("server", Tags=["tag:server"]),
        pc("phone", os_name="android"),
    ]
    status = {
        "BackendState": "Running",
        "Self": pc("here"),
        "User": {"1": {"LoginName": "owner@example.com"}},
        "Peer": {peer["HostName"]: peer for peer in peers},
    }
    answering(monkeypatch, status=status)
    net = TailscaleNet()
    assert [(found.name, found.dns_name, found.id) for found in net.my_other_pcs()] == [
        ("desk", "desk.tail.test", "id-desk")
    ]
    assert net.me().login == "owner@example.com"


ZERO = "0001-01-01T00:00:00Z"


def _devices_net(monkeypatch, peers, own=None):
    own = own or pc("desk-pc", os_name="windows")
    answering(
        monkeypatch,
        status={
            "BackendState": "Running",
            "Self": own,
            "User": {"1": {"LoginName": "owner@example.com"}},
            "Peer": {f"key{i}": peer for i, peer in enumerate(peers)},
        },
    )
    return TailscaleNet()


def test_devices_lists_own_untagged_ones_this_pc_first_then_pcs_then_phones(monkeypatch):
    peers = [
        pc("pixel", os_name="android", Online=False, LastSeen="2026-12-18T10:00:00Z"),
        pc("zeta"),
        pc("friend", user=2),
        pc("server", Tags=["tag:server"]),
        pc("Alpha", LastSeen=ZERO),
        pc("iphone", os_name="iOS"),
    ]
    found = _devices_net(monkeypatch, peers).my_devices()
    assert [(d.name, d.is_this_pc, d.is_phone) for d in found] == [
        ("desk-pc", True, False),
        ("Alpha", False, False),
        ("zeta", False, False),
        ("iphone", False, True),
        ("pixel", False, True),
    ]
    by_name = {d.name: d for d in found}
    assert by_name["Alpha"].last_seen is None  # Tailscale's zero time means not known
    assert by_name["pixel"].last_seen == "2026-12-18T10:00:00Z" and not by_name["pixel"].online


def test_a_device_missing_fields_is_still_listed(monkeypatch):
    bare = {"UserID": 1, "DNSName": "lonely.tail.test."}
    nameless = {"UserID": 1}
    found = _devices_net(monkeypatch, [bare, nameless]).my_devices()
    assert [(d.name, d.online, d.os, d.last_seen) for d in found[1:]] == [
        ("lonely", False, "", None),
        ("unnamed device", False, "", None),
    ]


def test_devices_use_the_short_timeout(monkeypatch):
    seen = []

    def run(argv, **kwargs):
        seen.append(kwargs["timeout_s"])
        raise FleetError("tailscale didn't finish in 8 seconds")

    monkeypatch.setattr(tailscale, "run_program", run)
    with pytest.raises(tailscale.DevicesUnavailable):
        TailscaleNet().my_devices()
    assert seen == [tailscale.DEVICES_TIMEOUT_S] and seen[0] < 20


@pytest.mark.parametrize(
    ("done", "expected"),
    [
        (FleetError("couldn't run tailscale: secret path"), tailscale.NOT_INSTALLED),
        (FleetError("tailscale didn't finish in 8 seconds"), tailscale.UNREADABLE),
        (Done(1, b"", "node key abc123 failed"), tailscale.UNREADABLE),
        (Done(0, b"not json", ""), tailscale.UNREADABLE),
        (Done(0, b"null", ""), tailscale.UNREADABLE),
        (Done(0, b"[]", ""), tailscale.UNREADABLE),
        (Done(0, b'{"BackendState": "NeedsLogin"}', ""), tailscale.SIGNED_OUT),
        (Done(0, b'{"BackendState": "Running", "Self": null}', ""), tailscale.UNREADABLE),
    ],
)
def test_devices_fail_with_fixed_words_only(monkeypatch, done, expected):
    def run(argv, **kwargs):
        if isinstance(done, Exception):
            raise done
        return done

    monkeypatch.setattr(tailscale, "run_program", run)
    with pytest.raises(tailscale.DevicesUnavailable) as caught:
        TailscaleNet().my_devices()
    assert caught.value is expected
    assert "abc123" not in caught.value.words + caught.value.fix


def test_odd_peers_are_skipped_not_a_crash(monkeypatch):
    net = _devices_net(monkeypatch, [None, "x", pc("ok")])
    assert [d.name for d in net.my_devices()] == ["desk-pc", "ok"]
    answering(monkeypatch, status=None)
    with pytest.raises(FleetError):
        TailscaleNet().my_other_pcs()


def test_this_pc_is_online_only_when_tailscale_says_so_and_names_are_unique(monkeypatch):
    own = pc("desk-pc", Online=False)
    twin_a = {**pc("same"), "DNSName": "same.tail.test."}
    twin_b = {**pc("same"), "DNSName": "same-1.tail.test."}
    found = _devices_net(monkeypatch, [twin_a, twin_b], own).my_devices()
    assert [(d.name, d.online) for d in found] == [
        ("desk-pc", False),
        ("same", True),
        ("same-1", True),
    ]


def test_a_port_already_served_is_refused(monkeypatch):
    answering(monkeypatch, serve={"Foreground": {"session": {"TCP": {"8480": {}}}}})
    monkeypatch.setattr(tailscale, "start_tied", lambda *a, **k: pytest.fail("served over it"))
    with pytest.raises(Refused, match="already served"), TailscaleNet().publish(1234):
        pass


def test_no_stand_in_in_src():
    for path in SRC.rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        assert "stand_in" not in text.lower() and "standin" not in text.lower(), path
        built = {
            node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
            for node in ast.walk(ast.parse(text))
            if isinstance(node, ast.Call)
        }
        assert "HTTPConnection" not in built, path
        assert "TailscaleNet" not in built or path.parent.name == "cli", path
    connection = TailscaleNet().connect(
        PeerPc("a", "a.test", "100.0.0.1", "k", "linux", True, ""), 1
    )
    assert isinstance(connection, http.client.HTTPSConnection)


# A stand-in for fleet: ties a sleeping child to itself, says its pid, and waits to be killed.
PARENT = """
import sys, time
from signal_fleet.link.child import start_tied
child = start_tied([sys.executable, "-c", "import time; time.sleep(60)"])
print(child.pid, flush=True)
time.sleep(60)
"""


def is_running(pid: int) -> bool:
    if os.name != "nt":
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
        except FileNotFoundError:
            return False
        return stat.rsplit(")", 1)[1].split()[0] != "Z"
    kernel32 = ctypes.WinDLL("kernel32")
    handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    if not handle:
        return False
    try:
        return kernel32.WaitForSingleObject(handle, 0) != 0
    finally:
        kernel32.CloseHandle(handle)


def test_served_child_dies_with_fleet():
    """Attack break 9."""
    # The base interpreter: a venv's launcher would be a second process in between.
    python = getattr(sys, "_base_executable", sys.executable)
    parent = subprocess.Popen(
        [python, "-c", PARENT],
        env={**os.environ, "PYTHONPATH": str(SRC)},
        stdout=subprocess.PIPE,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        child = int(parent.stdout.readline())
        assert is_running(child)
    finally:
        parent.kill()
        parent.wait()
        parent.stdout.close()
    deadline = time.monotonic() + 10
    while is_running(child) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not is_running(child)
