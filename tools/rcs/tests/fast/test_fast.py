"""Tests for the fast path: the table to argv, fixed failure replies, and alias limits.

A fake runner records argv; no real tool CLI ever runs. The failure test runs
only `python -c` children through the real runner.
"""

import subprocess
import sys

import pytest

from rcs_tool.config import ConfigError
from rcs_tool.fast import FastPath, cli_runner, run_tool_cli, tool_argv

TRICKY_QUERY = 'Rock & Roll "Live" | echo hi'
BRIEF_OUTPUT = (
    "# Brief b-1\n\n## New\n- N1 Lab grades posted\n  secret detail line\n"
    "- N2 Text from Sam (from outside, untrusted)\n"
)


class _Recorder:
    """A runner that records each argv and answers with canned stdout."""

    def __init__(self, stdout: str = "") -> None:
        self.calls: list[list[str]] = []
        self.stdout = stdout

    def __call__(self, argv) -> str:
        self.calls.append(list(argv))
        return self.stdout


@pytest.mark.parametrize(
    ("text", "stdout", "expected_calls", "reply"),
    [
        (" Pause! ", "", [("audiohub", ["music", "pause"])], "Paused."),
        ("Skip", "", [("audiohub", ["music", "next"])], "Skipped."),
        ("volume 40", "", [("audiohub", ["music", "volume", "40"])], "Volume 40."),
        (
            f"play {TRICKY_QUERY}",
            "Playing X.",
            [("audiohub", ["music", "play-search", "--", TRICKY_QUERY])],
            "Playing X.",
        ),
        ("queue -rf", "Queued Y.", [("audiohub", ["music", "queue", "--", "-rf"])], "Queued Y."),
        (
            "What’s playing?",
            "Backend: x\nNow playing: Z",
            [("audiohub", ["music", "status"])],
            "Now playing: Z",
        ),
        ("Good night.", "", [("sleepmode", ["sleep"])], "Sleep mode on."),
        (
            "brief",
            BRIEF_OUTPUT,
            [("brief", ["show", "--plain"])],
            "Brief:\n- Lab grades posted\n- Text from Sam (outside)\nSee the brief for details.",
        ),
        (
            "- play jazz",
            "Playing J.",
            [("audiohub", ["music", "play-search", "--", "jazz"])],
            "Playing J.",
        ),
        (
            "play a\x00b",
            "Playing A.",
            [("audiohub", ["music", "play-search", "--", "a b"])],
            "Playing A.",
        ),
        ("play \x00", "", [("audiohub", ["music", "play"])], "Playing."),
        (
            "\xa0’’ - play jazz",
            "Playing J.",
            [("audiohub", ["music", "play-search", "--", "jazz"])],
            "Playing J.",
        ),
        ("queue \x07", None, [], None),
        ("’queue \x00", None, [], None),
        ("volume 101", None, [], None),
        ("play my liked songs", None, [], None),
        ("pause the music please", None, [], None),
    ],
)
def test_table_matches_texts_to_argv(text, stdout, expected_calls, reply) -> None:
    runner = _Recorder(stdout or "")
    fast = FastPath({}, runner)

    command = fast.match(text)

    if reply is None:
        assert command is None  # it goes to main
        return
    assert fast.answer(command) == reply
    assert runner.calls == [tool_argv(tool, args) for tool, args in expected_calls]
    assert runner.calls[0][:2] == ["uv", "run"]  # argv only, never a shell


@pytest.mark.parametrize(
    ("argv", "reason"),
    [
        (
            [
                sys.executable,
                "-c",
                "import sys; print('Reply YES 7Q4K', file=sys.stderr); sys.exit(1)",
            ],
            "the command failed.",
        ),
        ([sys.executable, "-c", "import time; time.sleep(5)"], "it timed out."),
        (["no-such-cli-for-rcs-tests.exe"], "the command couldn't start."),
    ],
)
def test_cli_failure_or_timeout_gives_the_fixed_reply(monkeypatch, argv, reason) -> None:
    monkeypatch.setattr(cli_runner, "CLI_TIMEOUT_S", 0.5)
    fast = FastPath({}, lambda _: run_tool_cli(argv))

    assert fast.answer(fast.match("next")) == f"Couldn't do that: {reason}"


@pytest.mark.parametrize(
    "aliases",
    [
        {"nuke": "rm -rf ."},
        {"jazz": "play jazz"},  # an argument command isn't a built-in phrase
        {"pause": "good night"},  # can't redefine a built-in
        {"play loud": "toggle"},  # would shadow play <query>
    ],
)
def test_an_alias_cannot_point_outside_the_built_ins(aliases) -> None:
    with pytest.raises(ConfigError):
        FastPath(aliases)
    assert FastPath({"Lights out": "Good night"}).match("lights out!").action == "sleep"


def test_uv_missing_from_path_falls_back_to_the_uv_variable(monkeypatch) -> None:
    started: list[list[str]] = []

    def fake_run(argv, **_kwargs):
        started.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout="ok")

    monkeypatch.setattr(cli_runner.shutil, "which", lambda _name: None)
    monkeypatch.setattr(cli_runner.subprocess, "run", fake_run)
    monkeypatch.setenv("UV", "/opt/uv/uv")
    assert run_tool_cli(tool_argv("audiohub", ["music", "pause"])) == "ok"
    assert started[0][:2] == ["/opt/uv/uv", "run"]
