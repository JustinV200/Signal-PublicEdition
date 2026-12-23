"""Tests for the logind idle parsing and the off-Windows failure mode."""

import sys

import pytest

from signal_brief.presence import idle
from signal_brief.presence.idle import parse_logind_idle

NOW_S = 1_700_000_000.0


@pytest.mark.parametrize(
    ("output", "expected_ms"),
    [
        ("IdleHint=yes\nIdleSinceHint=1699999990000000\n", 10_000),  # idle since 10 s ago
        ("IdleSinceHint=1700000005000000\nIdleHint=yes\n", 0),  # clock skew never goes negative
        ("IdleHint=no\nIdleSinceHint=0\n", 0),  # active now
        ("IdleHint=no\nIdleSinceHint=1699999990000000\n", 0),  # active; stamp is stale
    ],
)
def test_logind_output_gives_idle_ms(output: str, expected_ms: int) -> None:
    assert parse_logind_idle(output, NOW_S) == expected_ms


@pytest.mark.parametrize("output", ["", "IdleHint=yes\nIdleSinceHint=0\n", "IdleHint=\n"])
def test_logind_output_without_a_hint_raises_oserror(output: str) -> None:
    with pytest.raises(OSError):
        parse_logind_idle(output, NOW_S)


def test_off_windows_without_a_session_raises_oserror_not_attribute_error(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.delenv("XDG_SESSION_ID", raising=False)
    with pytest.raises(OSError):
        idle.idle_ms()
