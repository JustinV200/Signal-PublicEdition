"""A world for room run tests: the real manager and RoomRuns over fake agents, clock and usage.

A RunSession "starts processes" the moment it is opened and they stay alive until a close
succeeds, which a test can make fail. It answers only when the test says so.
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from signal_hub_notify import Notifier

from claude_sessions.agents import (
    AssistantText,
    Question,
    QuestionOption,
    SessionIdentified,
    TurnEnded,
)
from claude_sessions.daemon import ManagerDeps, SessionManager
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.rooms import RoomRuns, RunSpec
from claude_sessions.daemon.session import SessionError, SessionRecord
from claude_sessions.roles import RoomPolicy
from support.fakes import FakeAdapter, FakeAgentSession, FakeApprover

ROOMS = ("ab" * 32, "cd" * 32, "ef" * 32)
MEMBER = "12" * 32
# Loop turns enough for every ready task to finish what it can.
SETTLE_TURNS = 40
QUESTION = Question("which?", "", (QuestionOption("a", ""), QuestionOption("b", "")), False, None)


def run_id(number: int) -> str:
    """A run id in the shape callers use."""
    return f"{number:032x}"


def spec(run: str, lane: str = "own", room: str = ROOMS[0], **changes: Any) -> RunSpec:
    """A valid run spec for a lane."""
    fields = {"max_s": 600, "folder": "", "full_auto": False, "text": "hi"} | changes
    folder = fields["folder"] if lane in ("request", "read_only") else fields["folder"] or "."
    mode = "read_only_agent" if lane == "read_only" else "secure"
    may_ask = lane in ("own", "others")  # as the start op sets it
    policy = RoomPolicy(room, mode, ("Read",), folder, fields["full_auto"], may_ask)
    return RunSpec(run, lane, policy, fields["text"], None, fields["max_s"], MEMBER)


class RunSession(FakeAgentSession):
    """An agent that stays busy until told, and whose processes outlive a failed close."""

    def __init__(self, launch_spec, ask) -> None:
        super().__init__(launch_spec)
        self.run = launch_spec.agent_id
        self.ask = ask
        self.is_alive = True
        self.close_failures = 0
        self._asking: asyncio.Task | None = None
        self.answers: dict[str, str] | None = None

    async def send(self, prompt: str) -> None:
        self.prompts.append(prompt)

    def finish(self, text: str) -> None:
        """End the turn with an answer."""
        self._events.put_nowait(AssistantText(text))
        self._events.put_nowait(TurnEnded(self.session_id, text, False, None, 0.0))

    def fail(self) -> None:
        """End the turn with an error."""
        self._events.put_nowait(TurnEnded(self.session_id, "", True, "boom", 0.0))

    def start_asking(self) -> None:
        """Raise a question, as the agent's ask tool would."""
        if self._asking is None or self._asking.done():
            self._asking = asyncio.create_task(self._ask())

    async def _ask(self) -> None:
        self.answers = await self.ask((QUESTION,))

    async def start(self) -> None:
        self._events.put_nowait(SessionIdentified(self.session_id))

    async def close(self) -> None:
        if self.close_failures > 0:
            self.close_failures -= 1
            raise RuntimeError("still alive")
        self.is_alive = False
        await super().close()


class RunAdapter(FakeAdapter):
    """Opens RunSessions; can be told to fail the next launches."""

    def __init__(self) -> None:
        super().__init__()
        self.launch_errors = 0
        self.on_open = None

    def open(self, launch_spec, decide, ask, log_call=None) -> RunSession:
        if self.launch_errors > 0:
            self.launch_errors -= 1
            raise ValueError("no CLI")
        if self.on_open:
            self.on_open(launch_spec)
        session = RunSession(launch_spec, ask)
        self.sessions.append(session)
        return session


class OpenQuestions:
    """The room runs' open questions, as their events show them; answer() skips one."""

    def __init__(self, world: "RunWorld") -> None:
        self.world = world
        self.waiting: dict[str, str] = {}  # run -> question id

    def see(self, event: dict) -> None:
        if event["type"] == "room_question":
            self.waiting[event["agent"]] = event["id"]
        elif event["type"] == "room_question_resolved":
            self.waiting.pop(event["agent"], None)

    def answer(self, run: str) -> None:
        question_id = self.waiting.pop(run, None)
        if question_id is not None:
            self.world.runs.questions.answer(run, question_id, None)


class FakeCheck:
    """The usage check: passes at once, or holds each caller until `release`."""

    def __init__(self) -> None:
        self.is_held = False
        self.pause_words: str | None = None
        self.waiting: list[asyncio.Future] = []

    async def __call__(self, settings, adapter) -> None:
        if self.is_held:
            future = asyncio.get_running_loop().create_future()
            self.waiting.append(future)
            await future
        if self.pause_words:
            raise SessionError(self.pause_words)

    def release(self) -> None:
        for future in self.waiting:
            if not future.done():
                future.set_result(None)
        self.waiting.clear()


class MemoryStore:
    """The agent records, kept as JSON text so a restart reads them as the file would."""

    private_root = None

    def __init__(self) -> None:
        self.saved: list[str] = []

    def load(self) -> list[SessionRecord]:
        return [SessionRecord.from_json(json.loads(text)) for text in self.saved]

    def past(self, claude_session_id: str) -> None:
        return None  # No conversation memory: these tests are about runs.

    def save(self, records) -> None:
        self.saved = [json.dumps(record.to_json()) for record in records]


class RunWorld:
    """One daemon's manager and RoomRuns, restartable over the same records."""

    def __init__(self, state_dir: Path) -> None:
        self.state_dir = state_dir
        self.adapter = RunAdapter()
        self.check = FakeCheck()
        self.store = MemoryStore()
        self.now = 1000.0
        self.boot()

    def boot(self) -> None:
        """Start a manager and its room runs (needs SESSIONS_STATE_DIR set to state_dir)."""
        bus = EventBus()
        self.questions = OpenQuestions(self)
        bus.add_observer(self.questions.see)
        notifier = Notifier("127.0.0.1", 1, self.state_dir / "no-hub-token")
        deps = ManagerDeps(
            store=self.store,
            adapter=self.adapter,
            approver=FakeApprover(),
            notifier=notifier,
            find_transcript_cwd=lambda _: None,
            clock=time.time,
            repo_roots=(self.state_dir,),
            bus=bus,
        )
        self.manager = SessionManager(deps)
        self.manager.load()
        self.runs = RoomRuns(self.manager, check=self.check, clock=lambda: self.now)

    async def restart(self) -> None:
        """Kill the daemon: its tasks end and (as job objects do) so do its processes."""
        tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for session in self.adapter.sessions:
            session.is_alive = False
        self.check.waiting.clear()
        self.boot()

    async def settle(self) -> None:
        """Let everything ready run."""
        for _ in range(SETTLE_TURNS):
            await asyncio.sleep(0)

    def session(self, run: str) -> RunSession:
        """The agent session opened for a run."""
        return next(s for s in self.adapter.sessions if s.run == run)

    def alive(self) -> list[str]:
        """The runs with something still alive."""
        return [s.run for s in self.adapter.sessions if s.is_alive]

    def state(self, run: str, room: str = ROOMS[0]) -> str:
        return self.runs.result(room, run)["state"]
