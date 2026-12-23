"""Tests for `rcs status`'s words: the `--check` verdict setup reads, and the engine version."""

import os

import pytest

from rcs_tool.cli.check import check_summary
from rcs_tool.cli.commands import OTHER_ENGINE, engine_words
from rcs_tool.config import PINNED_GMCLI_SHA256
from rcs_tool.engine import MESSAGES, EngineErrorKind
from rcs_tool.service.status import ALL_GOOD, DAEMON_DOWN

# How the daemon-down command ends: the Windows task script, or the systemd unit.
START = "-RunNow" if os.name == "nt" else "--start"
GOOD = {"paired": True, "phone": "responding", "daemon_running": True, "message": ALL_GOOD}


@pytest.mark.parametrize(
    ("report", "code", "words", "command_end"),
    [
        (GOOD, 0, ALL_GOOD, None),
        (
            {**GOOD, "paired": False, "message": MESSAGES[EngineErrorKind.NOT_PAIRED]},
            1,
            "Not paired with the phone.",
            "rcs pair",
        ),
        (
            {**GOOD, "paired": False, "message": MESSAGES[EngineErrorKind.NEEDS_REPAIR]},
            1,
            "The pairing has expired.",
            "rcs pair",
        ),
        ({**GOOD, "daemon_running": False, "message": DAEMON_DOWN}, 1, DAEMON_DOWN, START),
        (
            {**GOOD, "daemon_running": False, "message": MESSAGES[EngineErrorKind.PHONE_OFFLINE]},
            1,
            DAEMON_DOWN,
            START,
        ),
        (
            {"paired": None, "daemon_running": True, "message": "gmcli took too long."},
            1,
            "gmcli took too long.",
            None,
        ),
    ],
    ids=[
        "good",
        "not-paired",
        "expired",
        "daemon-down",
        "daemon-down-phone-offline",
        "doctor-failed",
    ],
)
def test_check_summary(report, code, words, command_end):
    exit_code, summary = check_summary(report)
    assert (exit_code, summary["words"]) == (code, words)
    command = summary["command"]
    assert (command is None) if command_end is None else command.endswith(command_end)


@pytest.mark.parametrize(
    ("sha256", "words"),
    [(PINNED_GMCLI_SHA256, "gmcli v1.2.0"), ("0" * 64, OTHER_ENGINE)],
    ids=["pinned", "own-build"],
)
def test_engine_words(sha256, words):
    assert engine_words(sha256) == words
