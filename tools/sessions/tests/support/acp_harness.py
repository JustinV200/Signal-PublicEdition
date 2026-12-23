"""The test side of fake_acp.py: its profile, and one AcpSession with a scripted owner.

Every agent gets a made-up id, and the kill helpers only look at processes younger than the
test run (see only_new_processes), so no test can touch another agent's.
"""

import asyncio
import contextlib
import json
import os
import sys
import time
import uuid
from collections.abc import Mapping
from pathlib import Path

import psutil

from claude_sessions.agents.acp import AcpAdapter, Launched
from claude_sessions.agents.adapter import LaunchSpec, ToolCall
from claude_sessions.agents.events import TurnEnded
from claude_sessions.daemon.session.errors import SessionError
from claude_sessions.processes import kill_marked, marked, marked_processes

FAKE = Path(__file__).with_name("fake_acp.py")
STARTED = time.time()
WAIT_S = 30.0


def only_new_processes(monkeypatch) -> None:
    """Make the marker scans skip processes older than this test run.

    A safety net, and speed: reading every process's environment takes a second on Windows.
    """
    every = psutil.process_iter

    def newer():
        for process in every():
            with contextlib.suppress(psutil.Error):
                if process.create_time() >= STARTED - 1:
                    yield process

    monkeypatch.setattr(marked.psutil, "process_iter", newer)


def do(*rounds: list) -> str:
    """The prompt that scripts the fake: one list of steps per session/prompt."""
    return "do: " + json.dumps(list(rounds))


class FakeProfile:
    """The fake's facts, as OpenCode's profile will give them."""

    name = "fake"

    def __init__(self, log: Path, start: Mapping | None = None) -> None:
        self.log = log
        self.start_as = dict(start or {})

    async def prepare(self, spec: LaunchSpec) -> Launched:
        keep = ("PATH", "SYSTEMROOT", "TEMP", "TMP", "HOME", "LANG")
        env = {key: os.environ[key] for key in keep if key in os.environ}
        env |= {"FAKE_ACP_LOG": str(self.log), "FAKE_ACP_START": json.dumps(self.start_as)}
        return Launched((sys.executable, str(FAKE)), env, ())

    def is_session_id(self, text: str) -> bool:
        return text.startswith("ses_")

    def answerer(self, spec, decide, log_call):
        class Gate:
            def see(self, update: Mapping) -> None:
                pass

            async def allows(self, tool_call: Mapping) -> bool:
                call = ToolCall(str(tool_call.get("title")), tool_call.get("rawInput") or {}, None)
                return await decide(call)

        return Gate()

    def overrun_pid(self, update: Mapping) -> int | None:
        metadata = (update.get("rawOutput") or {}).get("metadata") or {}
        if metadata.get("status") != "running":
            return None
        pid = metadata.get("pid")
        return pid if isinstance(pid, int) else 0

    def is_retry(self, update: Mapping) -> bool:
        return (update.get("_meta") or {}).get("opencode/retry") is not None

    def compaction(self, update: Mapping) -> str | None:
        status = (update.get("_meta") or {}).get("opencode/compaction", {}).get("status")
        return status if status in ("completed", "failed") else None

    def error_words(self, data: object) -> str | None:
        return None

    def model_value(self, model: str) -> str:
        return f"fake/{model}"


class Run:
    """One session on the fake, its events as they come, and the owner's cards.

    A card (one decide call) waits in `cards` until the test answers its future, unless
    `answer` says what every card gets at once.
    """

    def __init__(
        self,
        folder: Path,
        start: Mapping | None = None,
        answer: bool | None = None,
        resume: str | None = None,
        timeout_s: float = 90.0,
        profile=None,
        model: str = "m",
        agent_id: str | None = None,
    ) -> None:
        self.agent_id = agent_id or f"u3a-test-{uuid.uuid4().hex}"
        self.log = folder / f"{self.agent_id}.log"
        self.answer = answer
        self.cards: list[asyncio.Future] = []
        self.asked: list[tuple[dict, int]] = []  # Per card: (its input, turns ended before it).
        self.open_cards = 0
        self.events: list = []
        self.ends: list[TurnEnded] = []
        self.death: str | None = None  # Why events() said the agent went away.
        self._changed = asyncio.Event()
        session_id = None if resume else str(uuid.uuid4())
        spec = LaunchSpec(folder, model, "default", session_id, resume, "manager", self.agent_id)
        adapter = AcpAdapter(profile or FakeProfile(self.log, start), timeout_s)
        self.session = adapter.open(spec, self.decide, self.ask)
        self._reader: asyncio.Task | None = None

    async def decide(self, call: ToolCall) -> bool:
        card = asyncio.get_running_loop().create_future()
        if self.answer is not None:
            card.set_result(self.answer)
        self.cards.append(card)
        self.asked.append((dict(call.tool_input), len(self.ends)))
        self.open_cards += 1
        self._changed.set()
        try:
            return await card
        finally:
            self.open_cards -= 1

    async def ask(self, questions):
        return {questions[0].text: questions[0].options[0].label}

    async def __aenter__(self) -> "Run":
        await self.session.start()
        self._reader = asyncio.create_task(self._read())
        return self

    async def __aexit__(self, *error) -> None:
        try:
            await self.session.close()
        finally:
            kill_marked({self.agent_id})
            if self._reader is not None:
                await asyncio.wait_for(self._reader, WAIT_S)

    async def _read(self) -> None:
        try:
            async for event in self.session.events():
                self.events.append(event)
                if isinstance(event, TurnEnded):
                    self.ends.append(event)
                self._changed.set()
        except SessionError as error:
            self.death = str(error)

    async def until(self, is_done) -> None:
        """Wait until is_done() holds (checked at each event and card)."""
        async with asyncio.timeout(WAIT_S):
            while not is_done():
                self._changed.clear()
                with contextlib.suppress(TimeoutError):
                    async with asyncio.timeout(0.05):
                        await self._changed.wait()

    async def turn_end(self, number: int = 1) -> TurnEnded:
        """The number-th turn end."""
        await self.until(lambda: len(self.ends) >= number)
        return self.ends[number - 1]

    async def turn(self, *rounds: list) -> TurnEnded:
        """Send a scripted turn and wait for its end."""
        number = len(self.ends) + 1
        await self.session.send(do(*rounds))
        return await self.turn_end(number)

    def received(self) -> list[dict]:
        """Everything the fake was sent, in order."""
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    def prompts(self) -> list[str]:
        return [
            m["params"]["prompt"][0]["text"]
            for m in self.received()
            if m.get("method") == "session/prompt"
        ]

    def outcomes(self) -> list[str]:
        """What each permission request was answered with: an optionId or "cancelled"."""
        outcomes = []
        for message in self.received():
            outcome = (message.get("result") or {}).get("outcome")
            if outcome:
                outcomes.append(outcome.get("optionId") or outcome["outcome"])
        return outcomes

    def spawned(self) -> list[tuple[str, int]]:
        path = Path(f"{self.log}.pids")
        if not path.exists():
            return []
        lines = path.read_text(encoding="utf-8").split("\n")
        return [(kind, int(pid)) for kind, pid in (line.split() for line in lines if line)]

    def left(self) -> list[int]:
        """Marked processes still alive."""
        return [process.pid for process in marked_processes({self.agent_id})]
