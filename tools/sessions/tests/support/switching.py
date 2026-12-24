"""Fakes for moving an agent to another source: a second agent that can stall, fail to
start or close slowly, and the settings and server list that make "local" usable.

FakeAdapter's sessions answer each prompt at once; these also let a test hold a close open,
send events while it closes, and call the approval and question callbacks.
"""

import asyncio
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from claude_sessions.agents import AgentEvent, LaunchSpec, RoutingAdapter
from claude_sessions.agents.local import LocalModel
from claude_sessions.models import Source
from claude_sessions.models.picks import pick_inputs
from support.fakes import FakeAdapter, FakeAgentSession

TARGET = "local/warm"
TARGET_LABEL = "warm, local"
USED_UP = json.dumps(
    {
        "verdict": "pause",
        "code": "over_limit",
        "reason": "",
        "windows": {
            "seven_day": {"used_pct": 100, "resets_at": "2099-01-01T09:00:00Z", "is_fresh": True}
        },
    }
).encode()


def silent(prompt: str, session_id: str) -> list[AgentEvent]:
    """A turn that says nothing and doesn't end."""
    return []


class SwitchSession(FakeAgentSession):
    """A FakeAgentSession a test (or a seed) can make misbehave."""

    def __init__(self, spec: LaunchSpec, reply: Callable) -> None:
        super().__init__(spec, reply)
        self.start_error: Exception | None = None
        self.during_close: list[AgentEvent] = []
        self.close_gate: asyncio.Event | None = None
        self.close_hangs = False
        self.is_gone = False  # The process has ended: closed, or died.
        self.decide: Any = None
        self.ask: Any = None

    async def start(self) -> None:
        if self.start_error is not None:
            self.is_gone = True
            raise self.start_error
        await super().start()

    def emit(self, *events: AgentEvent) -> None:
        for event in events:
            self._events.put_nowait(event)

    def die(self) -> None:
        self.is_gone = True
        super().die()

    async def close(self) -> None:
        self.emit(*self.during_close)
        self.during_close = []
        if self.close_hangs:
            await asyncio.Event().wait()
        if self.close_gate is not None:
            await self.close_gate.wait()
        self.is_gone = True
        await super().close()


class SwitchAdapter(FakeAdapter):
    """A FakeAdapter opening SwitchSessions; `on_open` sets each one up."""

    def __init__(self) -> None:
        super().__init__()
        self.open_error: Exception | None = None
        self.on_open: Callable[[SwitchSession], None] = lambda session: None

    def open(self, spec, decide, ask, log_call=None) -> SwitchSession:
        if self.open_error is not None:
            raise self.open_error
        session = SwitchSession(spec, self.reply)
        session.decide, session.ask = decide, ask
        self.sessions.append(session)
        self.on_open(session)
        return session


def two_sources() -> tuple[RoutingAdapter, SwitchAdapter, SwitchAdapter]:
    """A router over a fake Claude and a fake local agent: (router, claude, local)."""
    claude, local = SwitchAdapter(), SwitchAdapter()
    return RoutingAdapter({Source.CLAUDE: claude, Source.LOCAL: local}), claude, local


def turn_local_on(settings_file: Path, monkeypatch) -> None:
    """Switch both sources on and give the local server one model, without a server."""
    on = {"claude": True, "local": True}
    local = {"base_url": "http://127.0.0.1:1"}
    settings_file.write_text(json.dumps({"version": 1, "sources": on, "local": local}))

    async def listed(url: str) -> tuple[LocalModel, ...]:
        return (LocalModel("warm", 32_768, True, None, None, True),)

    monkeypatch.setattr("claude_sessions.daemon.lifecycle.switch_checks.list_local", listed)

    async def unchecked(*args) -> None:
        """No server to look at for the file behind the name."""

    monkeypatch.setattr("claude_sessions.models.pins.verify.refuse_disguised", unchecked)


def use_up_claude(monkeypatch: Any) -> None:
    """Have the usage tool say Claude's weekly usage is gone."""

    async def used_up(args, stdin, timeout_s) -> bytes:
        return USED_UP

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", used_up)
    pick_inputs.forget()
