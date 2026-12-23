"""The test side of fake_codex.py: an adapter on it, and one CodexSession with a scripted
owner. The gate stands in for ToolGate (role limits, then the role's auto-approved tools, then the
owner).
"""

import asyncio
import contextlib
import json
import sys
import uuid
from pathlib import Path

from claude_sessions.agents.adapter import LaunchSpec, ToolCall
from claude_sessions.agents.codex import CodexAdapter, CodexDeps
from claude_sessions.agents.events import TurnEnded
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import kill_marked
from support.acp_harness import WAIT_S, only_new_processes

__all__ = ["CodexHarness", "FakeGate", "do", "fake_deps", "only_new_processes"]

FAKE = Path(__file__).with_name("fake_codex.py")
SERVERS = {"sessions": {"command": "/usr/bin/uv", "args": ["run", "x"], "env": {"A": "b"}}}


_TIMES = ("control_timeout_s", "status_timeout_s", "stop_grace_s")


def do(*steps: dict) -> str:
    """The prompt that scripts the fake."""
    return "do: " + json.dumps(list(steps))


class FakeGate:
    def __init__(self, spec, limits, decide, log_call) -> None:
        self.limits, self.decide = limits, decide

    async def allows(self, call: ToolCall, paths: tuple[Path, ...]) -> bool:
        name = call.tool_name
        if not self.limits.is_allowed(name):
            return False
        if name.startswith("mcp__") and self.limits.is_auto_approved(name):
            return True
        return await self.decide(call) is True


def fake_deps(log: Path, servers: dict = SERVERS, gate=FakeGate, **settings) -> CodexDeps:
    """An adapter's deps on the fake; `settings` are fake_codex's, plus the timeouts in _TIMES."""
    times = {key: settings.pop(key) for key in _TIMES if key in settings}
    argument = "--fake=" + json.dumps({"log": str(log), **settings})
    return CodexDeps(
        codex=(sys.executable, str(FAKE)),
        gate=gate,
        servers=lambda spec: servers,
        extra_argv=(argument,),
        **times,
    )


class CodexHarness:
    """One session on the fake, its events and the owner's answers."""

    def __init__(
        self,
        tmp_path: Path,
        spec: dict | None = None,
        log=None,
        cwd=None,
        state=None,
        deps=None,
        **settings,
    ) -> None:
        self.log = log or tmp_path / "fake.log"
        self.cwd = cwd or tmp_path / "repo"
        self.cwd.mkdir(exist_ok=True)
        self.agent_id = f"codex-test-{uuid.uuid4().hex}"
        given = {"model": "gpt-6.2-sol", "permission_mode": "default", "role": "manager"}
        given |= {"session_id": str(uuid.uuid4()), "agent_id": self.agent_id}
        given |= spec or {}
        if given.get("resume"):
            given["session_id"] = None
        self.spec = LaunchSpec(cwd=self.cwd, **given)
        self.adapter = CodexAdapter(
            state or tmp_path / "state", deps or fake_deps(self.log, **settings)
        )
        self.calls: list[ToolCall] = []
        self.asked: list = []
        self.verdict = True  # True, False, or an asyncio.Event to wait on before allowing.
        self.answers: dict | None = None
        self.events: list = []
        self.error: SessionError | None = None
        self.session = self.adapter.open(self.spec, self.decide, self.ask)
        self._reading: asyncio.Task | None = None

    async def decide(self, call: ToolCall) -> bool:
        self.calls.append(call)
        if isinstance(self.verdict, asyncio.Event):
            await self.verdict.wait()
            return True
        return self.verdict

    async def ask(self, questions):
        self.asked.extend(questions)
        return self.answers

    async def start(self) -> None:
        await self.session.start()
        self._reading = asyncio.create_task(self._read())

    async def _read(self) -> None:
        try:
            async for event in self.session.events():
                self.events.append(event)
        except SessionError as error:
            self.error = error

    async def close(self) -> None:
        with contextlib.suppress(SessionError):
            await self.session.close()
        if self._reading is not None:
            await asyncio.wait_for(self._reading, WAIT_S)
        kill_marked({self.agent_id})

    def ends(self) -> list[TurnEnded]:
        return [event for event in self.events if isinstance(event, TurnEnded)]

    def of(self, kind: type) -> list:
        return [event for event in self.events if isinstance(event, kind)]

    async def until(self, check) -> None:
        async with asyncio.timeout(WAIT_S):
            while not check():
                await asyncio.sleep(0.01)

    async def turn(self, *steps: dict) -> TurnEnded:
        """Send one scripted prompt and wait for its end."""
        before = len(self.ends())
        await self.session.send(do(*steps))
        return await self.ended(before)

    async def ended(self, before: int = 0) -> TurnEnded:
        await self.until(lambda: len(self.ends()) > before)
        return self.ends()[before]

    def logged(self) -> list[dict]:
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def received(self, method: str) -> list[dict]:
        return [m.get("params", {}) for m in self.logged() if m.get("method") == method]

    def ran(self) -> list[str]:
        return [m["ran"] for m in self.logged() if "ran" in m]

    def replies(self) -> list:
        return [m["reply"] for m in self.logged() if "answered" in m]
