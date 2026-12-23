"""Shared fakes: a sessions daemon client and other tools' CLIs. Nothing real is reached."""

from dataclasses import dataclass, field
from typing import Any

import pytest

from signal_scheduler.client import ToolResult

OK = ToolResult(0, "", "")
GO = ToolResult(0, '{"verdict": "go", "code": "ok", "reason": ""}', "")


@dataclass
class FakeSessions:
    """Answers ensure_main with main's id and records every call."""

    calls: list[tuple[str, dict]] = field(default_factory=list)
    answer: dict = field(default_factory=lambda: {"queued": False})

    def call(self, op: str, args: dict[str, Any] | None = None) -> Any:
        self.calls.append((op, args or {}))
        return {"id": "main-1"} if op == "ensure_main" else self.answer

    def prompts(self) -> list[str]:
        """Every prompt sent to main, in order."""
        return [args["prompt"] for op, args in self.calls if op == "send"]


@dataclass
class FakeTools:
    """Fake tool CLIs: `answers` maps "<tool> <first arg>" to a result.

    The default is exit 0, and `usage check` says go.
    """

    answers: dict[str, ToolResult] = field(default_factory=lambda: {"usage check": GO})
    calls: list[list[str]] = field(default_factory=list)

    def __call__(self, tool: str, args: list[str], timeout: float | None = None) -> ToolResult:
        self.calls.append([tool, *args])
        return self.answers.get(f"{tool} {args[0]}", OK)


@pytest.fixture
def sessions() -> FakeSessions:
    return FakeSessions()


@pytest.fixture
def tools() -> FakeTools:
    return FakeTools()


@pytest.fixture(autouse=True)
def model_files(tmp_path_factory, monkeypatch):
    """Point config.toml and the model ceiling file at empty tmp paths (default model, no limit).

    Returns (config_file, ceiling_file); a test writes them to set a model or a ceiling.
    """
    folder = tmp_path_factory.mktemp("models")
    config_file, ceiling_file = folder / "config.toml", folder / "model-ceiling.json"
    monkeypatch.setattr("signal_scheduler.config.CONFIG_FILE", config_file)
    monkeypatch.setattr("signal_scheduler.config.EXAMPLE_CONFIG_FILE", folder / "none.toml")
    monkeypatch.setattr("signal_scheduler.actions.start_manager.CEILING_FILE", ceiling_file)
    return config_file, ceiling_file
