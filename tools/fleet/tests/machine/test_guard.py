"""The guard of conftest.py, proved: each way at the live Signal fails."""

import os
import socket
import subprocess

import pytest

from signal_fleet.proc import run_program

from .conftest import RealCall


@pytest.mark.parametrize(
    "call",
    [
        lambda: run_program(["schtasks", "/query"], timeout_s=1),
        lambda: run_program(["powershell", "-Command", "Stop-Process -Id 1"], timeout_s=1),
        lambda: subprocess.run(["systemctl", "--user", "stop", "signal-rooms"], check=False),
        lambda: subprocess.Popen("sessions shutdown", shell=True),
        lambda: os.system("taskkill /PID 1"),
        lambda: os.kill(1, 9),
        lambda: socket.create_connection(("127.0.0.1", 8766), timeout=1),
    ],
)
def test_a_real_call_fails_the_test(call, real_calls):
    with pytest.raises(RealCall):
        call()
    assert len(real_calls) == 1
    real_calls.clear()
