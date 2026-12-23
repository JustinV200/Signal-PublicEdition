"""Tests for HyprInputWatch, fed Hyprland events through a socket pair."""

import socket

import pytest

from sleepmode.config import InputSettings
from sleepmode.hyprland import input_watch


@pytest.fixture
def rig(monkeypatch):
    """(watch, the socket events are sent on, the Lua that was run)."""
    ours, theirs = socket.socketpair()
    ours.setblocking(False)
    ran: list[str] = []
    monkeypatch.setattr(input_watch, "event_socket", lambda: ours)
    monkeypatch.setattr(input_watch, "eval_lua", ran.append)
    watch = input_watch.HyprInputWatch(5.0, InputSettings(), clock=lambda: 0.0)
    yield watch, theirs, ran
    theirs.close()


def test_only_the_guards_input_event_wakes_even_split_across_reads(rig) -> None:
    watch, events, _ = rig
    events.sendall(b"openwindow>>x\ncustom>>signal-sleep ignored a media key\ncustom>>signal-")
    assert not watch.has_new_input()
    events.sendall(b"sleep input: a key\n")
    assert watch.has_new_input() and watch.has_new_input()


def test_another_processs_wake_counts_only_after_it_has_had_time_to_finish(rig) -> None:
    watch, events, _ = rig
    now = [0.0]
    watch._clock = lambda: now[0]
    events.sendall(f"custom>>signal-sleep {input_watch.WAKE_WORDS}\n".encode())
    assert not watch.has_new_input()  # a normal wake's own keeper exits on the state first
    now[0] = input_watch.WAKE_SETTLE_S
    assert watch.has_new_input()  # still up: a newer sleep's keeper, so it wakes everything


def test_a_config_reload_puts_the_guard_back_with_the_rest_of_the_grace(rig) -> None:
    watch, events, ran = rig
    events.sendall(b"configreloaded>>\n")
    assert not watch.has_new_input()
    assert len(ran) == 2 and "grace_ms = 5000" in ran[1]


def test_a_closed_event_socket_is_an_error(rig) -> None:
    watch, events, _ = rig
    events.close()
    with pytest.raises(OSError):
        watch.has_new_input()
