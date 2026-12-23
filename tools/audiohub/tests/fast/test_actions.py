"""Tests for FastPath.answer: the CLI each command runs, and what the hub says."""

import pytest

from audiohub.fast import FastCommand, FastCommandError, FastPath

BRIEF_OUTPUT = "# Brief\n- B1 Build failed on main\n  details\n- B2 Mail from Sam\n"


@pytest.mark.parametrize(
    ("command", "output", "argv_tail", "reply"),
    [
        (FastCommand("pause"), "Paused.\n", ["audiohub", "music", "pause"], "Paused."),
        (
            FastCommand("play_search", "jazz"),
            "\nPlaying Take Five.\n",
            ["audiohub", "music", "play-search", "--", "jazz"],
            "Playing Take Five.",
        ),
        (FastCommand("sleep"), "", ["sleepmode", "sleep"], "Sleep mode on."),
        (
            FastCommand("brief"),
            BRIEF_OUTPUT,
            ["brief", "show", "--plain"],
            "In the brief: Build failed on main. Mail from Sam.",
        ),
    ],
)
def test_each_command_runs_its_cli_and_says_its_answer(command, output, argv_tail, reply):
    calls = []

    def run(argv):
        calls.append(list(argv))
        return output

    assert FastPath(run).answer(command) == reply
    (argv,) = calls
    assert argv[:2] == ["uv", "run"] and argv[-len(argv_tail) :] == argv_tail


def test_a_failed_cli_is_said_with_fixed_wording():
    def run(argv):
        raise FastCommandError("it timed out.")

    assert FastPath(run).answer(FastCommand("next")) == "Couldn't do that: it timed out."
