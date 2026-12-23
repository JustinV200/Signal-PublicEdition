"""Aim the scheduler page's code at fake_scheduler_cli.py, with canned answers in a folder.

`SchedulerCli(monkeypatch, folder, token="tok-123")` patches the page's scheduler argv, the
tool-schedules argv, the comms CLI's argv (it reads the mail accounts) and the write token
file, so every command runs the fake in `folder`.
`canned` sets an answer; `calls` reads what was run (key, argv, stdin, token).
"""

import json
import sys
from pathlib import Path

from signal_console.server.tool_pages.comms._shared import cli
from signal_console.server.tool_pages.schedule import _cli, _sources, _writes

FAKE_CLI = str(Path(__file__).parent / "fake_scheduler_cli.py")


class SchedulerCli:
    """The fake scheduler command line and its canned answers."""

    def __init__(self, monkeypatch, folder: Path, token: str | None = "tok-123") -> None:
        self.folder = folder
        folder.mkdir(exist_ok=True)
        token_file = folder / "token"
        if token is not None:
            token_file.write_text(token, encoding="utf-8")
        monkeypatch.setattr(_cli, "TOKEN_FILE", token_file)
        monkeypatch.setattr(
            _cli, "scheduler_argv", lambda *args: [sys.executable, FAKE_CLI, str(folder), *args]
        )

        def tool_argv(project, command, *args):
            return [sys.executable, FAKE_CLI, str(folder), project, *args]

        monkeypatch.setattr(_sources, "tool_argv", tool_argv)
        monkeypatch.setattr(_writes, "tool_argv", tool_argv)
        monkeypatch.setattr(cli, "tool_argv", tool_argv)

    def canned(self, key: str, answer=None, *, exit_code: int = 0, stderr: str = "") -> None:
        """What the fake prints for `key`: JSON on stdout, a stderr line and an exit code."""
        if answer is not None:
            (self.folder / f"{key}.json").write_text(json.dumps(answer), encoding="utf-8")
        (self.folder / f"{key}-exit").write_text(str(exit_code))
        (self.folder / f"{key}-stderr").write_text(stderr, encoding="utf-8")

    def calls(self, key: str) -> list[dict]:
        """Each run of `key`: {key, argv, stdin, token}."""
        files = sorted((self.folder / "calls").glob("*.json"))
        return [call for call in (json.loads(f.read_text()) for f in files) if call["key"] == key]

    def was_never_run(self) -> bool:
        """True when no command ran at all."""
        return not (self.folder / "calls").exists()
