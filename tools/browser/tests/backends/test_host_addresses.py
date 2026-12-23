"""The PC's addresses on Linux, read from `ip` for the docker jobs' host block."""

import subprocess
import sys

import pytest

from browser_tool.backends.host_addresses import lookup_host_ipv4s

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="Linux reads `ip`")

IP_OUTPUT = (
    '[{"ifname": "lo", "addr_info": [{"local": "127.0.0.1"}]},'
    ' {"ifname": "wlan0", "addr_info": [{"local": "203.0.113.2"}, {"local": "10.0.0.7"}]},'
    ' {"ifname": "docker0", "addr_info": []}]'
)


def _answer(monkeypatch, stdout: str) -> None:
    def run(command, **_kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(subprocess, "run", run)


def test_every_interface_address_is_listed_and_bad_output_is_an_oserror(monkeypatch):
    _answer(monkeypatch, IP_OUTPUT)
    assert lookup_host_ipv4s() == {"127.0.0.1", "203.0.113.2", "10.0.0.7"}
    _answer(monkeypatch, "not json")
    with pytest.raises(OSError):
        lookup_host_ipv4s()
