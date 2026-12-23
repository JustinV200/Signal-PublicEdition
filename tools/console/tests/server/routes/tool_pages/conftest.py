"""Fixtures for the tool page routes: the console wired to the fake setup CLI and activity files."""

import json
import sys
from pathlib import Path

import pytest

FAKE_CLI = str(Path(__file__).parents[3] / "fakes" / "fake_setup_switches.py")


class PageKit:
    """The console, its canned setup answers, and helpers to read what the routes did."""

    def __init__(self, console) -> None:
        self.console = console
        self.folder = console.state_dir

    def canned(self, command: str, answer=None, *, exit_code: int = 0, stderr: str = "") -> None:
        """What the fake setup prints for `command` (JSON), its exit code and a last line."""
        if answer is not None:
            (self.folder / f"{command}.json").write_text(json.dumps(answer), encoding="utf-8")
        (self.folder / f"{command}-exit").write_text(str(exit_code))
        (self.folder / f"{command}-stderr").write_text(stderr, encoding="utf-8")

    def calls(self, command: str) -> list[list[str]]:
        """The argument lists the fake saw for `command`."""
        path = self.folder / "calls.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [call for call in map(json.loads, lines) if call[0] == command]

    def activity(self, tool: str) -> list[dict]:
        """The tool's activity rows, newest first."""
        path = self.folder / "activity" / f"{tool}.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [json.loads(line) for line in reversed(lines)]

    async def get(self, path: str):
        return await self.console.client.get(path, headers=self.console.page_headers())

    async def post(self, path: str, body: dict):
        return await self.console.client.post(path, json=body, headers=self.console.page_headers())


@pytest.fixture
def pages(console, monkeypatch) -> PageKit:
    """The console with its setup runner aimed at the fake CLI and some default answers."""
    monkeypatch.setattr(console.services.setup, "_prefix", [sys.executable, FAKE_CLI])
    kit = PageKit(console)
    row = {"id": "analysis-chamber", "state": "active", "active": True, "wired": True}
    kit.canned("status", [row])
    kit.canned("autostart", [])
    kit.canned("config", [])
    return kit
