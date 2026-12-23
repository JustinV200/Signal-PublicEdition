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

from signal_fleet.errors import Refused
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
