"""Tests for audiohub.audio.pipewire.pactl with fake or stand-in processes (no sound server)."""

import subprocess
import sys
import time

import pytest

from audiohub.audio.pipewire import pactl


def test_display_is_not_passed_on_and_the_call_has_a_time_limit(monkeypatch):
    seen = {}

    def fake_run(command, **options):
        seen.update(options, command=command)
        return subprocess.CompletedProcess(command, 0, stdout="ok", stderr="")

    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setattr(pactl.subprocess, "run", fake_run)
    assert pactl.run_pactl("info") == "ok"
    assert "DISPLAY" not in seen["env"] and seen["env"]["LC_ALL"] == "C.UTF-8"
    assert seen["command"] == ["pactl", "info"] and seen["timeout"] == pactl.PACTL_TIMEOUT_S
    assert seen["stdin"] == subprocess.DEVNULL


@pytest.mark.parametrize(
    "outcome",
    [
        subprocess.TimeoutExpired("pactl", 5),
        FileNotFoundError("pactl"),
        subprocess.CompletedProcess([], 1, stdout="", stderr="Connection failure"),
        subprocess.CompletedProcess([], 0, stdout="not json", stderr=""),
    ],
)
def test_every_failure_is_a_pactl_error(monkeypatch, outcome):
    def fake_run(command, **options):
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(pactl.subprocess, "run", fake_run)
    with pytest.raises(pactl.PactlError):
        pactl.list_objects("sinks")


def test_a_server_that_never_answers_costs_about_a_second(monkeypatch):
    # Device lookups run on the event loop, so a stuck server must not hold it.
    monkeypatch.setattr(pactl, "PACTL", sys.executable)  # a stand-in that hangs
    started = time.monotonic()
    with pytest.raises(pactl.PactlError, match="in time"):
        pactl.run_pactl("-c", "import time; time.sleep(30)")
    assert time.monotonic() - started < 3.0
