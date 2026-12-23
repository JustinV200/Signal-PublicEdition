"""The console wired to the fake scheduler CLI, for the scheduler page's routes."""

import json

import pytest
from fakes.scheduler_cli_kit import SchedulerCli


class SchedKit:
    """The console, the fake scheduler CLI, and helpers to call a route and read its activity."""

    def __init__(self, console, cli: SchedulerCli) -> None:
        self.console, self.cli = console, cli

    def activity(self) -> list[dict]:
        """The scheduler page's activity rows, newest first."""
        path = self.console.state_dir / "activity" / "scheduler.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [json.loads(line) for line in reversed(lines)]

    async def get(self, path: str):
        return await self.console.client.get(path, headers=self.console.page_headers())

    async def post(self, path: str, body: dict):
        return await self.console.client.post(path, json=body, headers=self.console.page_headers())


@pytest.fixture
def sched(console, monkeypatch) -> SchedKit:
    """The console with the scheduler CLI faked (write token `tok-123`)."""
    return SchedKit(console, SchedulerCli(monkeypatch, console.state_dir / "sched"))
