"""Fixtures for the desk providers: a context on throwaway folders and a fixed clock."""

import json
from datetime import datetime

import pytest

from signal_console.server.tool_pages import (
    ActivityLog,
    ProviderContext,
    ToolActivity,
)
from signal_console.server.tool_pages.desk.browser import PROVIDER as BROWSER
from signal_console.server.tool_pages.desk.keyforge import PROVIDER as KEYFORGE
from signal_console.server.tool_pages.desk.trading_desk import PROVIDER as TRADING_DESK
from signal_console.server.tool_pages.desk.vault import PROVIDER as VAULT
from signal_console.server.tool_pages.read_cache import MinuteCache
from signal_console.setup_cli import SetupRunner

NOW = datetime(2026, 12, 15, 12, 0).astimezone()


@pytest.fixture
def ctx(tmp_path, console) -> ProviderContext:
    """A context on the fake daemon, a throwaway repo and activity folder, and a fixed clock.

    The providers are module singletons and the clock is fixed, so each test starts with a
    fresh check cache (a held `check` from an earlier test would answer for this one).
    """
    for provider in (KEYFORGE, TRADING_DESK, VAULT):
        provider._check_cache = MinuteCache()
    BROWSER.invalidate_rules()
    return ProviderContext(
        repo_root=tmp_path,
        setup=SetupRunner(["unused"], tmp_path),
        daemon=console.services.daemon,
        activity=ToolActivity(ActivityLog(tmp_path / "activity"), "tool"),
        now=lambda: NOW,
    )


@pytest.fixture
def rows(tmp_path):
    """Reads the activity texts the providers wrote, oldest first."""

    def read() -> list[str]:
        path = tmp_path / "activity" / "tool.jsonl"
        lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        return [json.loads(line)["text"] for line in lines]

    return read
