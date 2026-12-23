"""Aim a provider at fake_chamber_cli.py, with canned answers in a folder.

`ChamberCli(monkeypatch, folder, module)` patches the provider module's `tool_argv` and
`run_tool_cli` so every command runs the fake in `folder` (the fake is generic: its first
argument is the command; `module` defaults to the chamber's, the hardware providers pass
theirs); `canned` sets an answer and `calls` reads what was run.
"""

import json
import sys
from pathlib import Path

from signal_console.server.tool_pages.agents import analysis_chamber
from signal_console.server.tool_pages.frame import run_tool_cli

FAKE_CLI = str(Path(__file__).parent / "fake_chamber_cli.py")


class ChamberCli:
    """The fake chamber command line and its canned answers."""

    def __init__(self, monkeypatch, folder: Path, module=analysis_chamber) -> None:
        self.folder = folder
        monkeypatch.setattr(
            module,
            "tool_argv",
            lambda project, command, *args: [sys.executable, FAKE_CLI, *args],
        )

        async def in_folder(argv, **limits):
            return await run_tool_cli(argv, cwd=folder, **limits)

        monkeypatch.setattr(module, "run_tool_cli", in_folder)

    def canned(self, command: str, answer=None, *, exit_code: int = 0, stderr: str = "") -> None:
        """What the fake prints for `command`: JSON on stdout, a stderr line and an exit code."""
        if answer is not None:
            (self.folder / f"{command}.json").write_text(json.dumps(answer), encoding="utf-8")
        (self.folder / f"{command}-exit").write_text(str(exit_code))
        (self.folder / f"{command}-stderr").write_text(stderr, encoding="utf-8")

    def calls(self, command: str) -> list[list[str]]:
        """The arguments each run of `command` got."""
        path = self.folder / "calls.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [call for call in map(json.loads, lines) if call[0] == command]
