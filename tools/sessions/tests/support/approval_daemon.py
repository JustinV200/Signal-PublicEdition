"""A daemon harness for the approval routing tests: the real router, gate, manager and IPC server.

Each session runs through the real Claude adapter over a FakeClient whose
script asks can_use_tool once per prompt (as the session's own call, or as a
subagent's when `subagent_id` is set) and records the SDK's answer. The call
is a Bash command (or `tool_name`), or an AskUserQuestion when `question_input` is set, which
goes through the real question router (daemon.questions). The desktop
dialogs, the brief runner and the presence clock are fakes; nothing shows a
window or runs `brief`.
"""

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from claude_agent_sdk import PermissionResult, SystemMessage, ToolPermissionContext
from signal_hub_notify import Notifier

from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.approvals import (
    ApprovalRouter,
    ConsoleApprover,
    DialogApprover,
    FullAutoLog,
    FullAutoSwitch,
    ViewerPresence,
)
from claude_sessions.approvals.presence import PRESENCE_TTL_S
from claude_sessions.daemon import (
    DaemonServer,
    ListenSpec,
    ManagerDeps,
    SessionManager,
    SessionStore,
)
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.questions import DialogAsker, PendingQuestions, QuestionRouter
from claude_sessions.ipc import DaemonEndpoint, call_daemon, subscribe
from claude_sessions.tokens import read_token
from support.fakes import FakeClient, FakeClientFactory, RecordingHub, assistant_text, result

HOST = "127.0.0.1"
WAIT_S = 5.0
TOOL_TITLE = "Claude wants to run git push"


class ApprovalDaemon:
    """One in-process daemon wired like serve(), with handles on its fakes."""

    def __init__(self, tmp_path: Path, timeout_s: float = WAIT_S) -> None:
        self.repo = tmp_path / "Demo"
        self.repo.mkdir()
        state_dir = tmp_path / ".state"
        state_dir.mkdir()
        self.now = 0.0
        self.subagent_id: str | None = None
        self.dialog_answer = True
        # When set, either dialog stays open until it is closed (cancelled), then sets
        # dialog_closed.
        self.is_dialog_held = False
        self.dialog_closed = asyncio.Event()
        self.dialog_titles: list[str] = []
        self.brief_argvs: list[list[str]] = []
        self.decisions: asyncio.Queue[PermissionResult] = asyncio.Queue()
        self.approvals: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        # The name the CLI asks about; not every one is a tool (SandboxNetworkAccess).
        self.tool_name = "Bash"
        # Set to an AskUserQuestion input to ask that instead of running Bash.
        self.question_input: dict[str, Any] | None = None
        # What the fake choose dialog picks (None: skipped), and the titles it showed.
        self.choose_answer: str | None = None
        self.choose_titles: list[str] = []
        self.questions: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.resolved_questions: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self.bus = EventBus()
        self.router = ApprovalRouter(
            console=ConsoleApprover(self._publish, timeout_s),
            dialog=DialogApprover(timeout_s, show_dialog=self._show_dialog),
            presence=ViewerPresence(clock=lambda: self.now),
            full_auto=FullAutoSwitch(state_dir / "full-auto.json"),
            full_auto_log=FullAutoLog(self._run_brief),
        )
        self.question_router = QuestionRouter(
            pending=PendingQuestions(self._publish, timeout_s),
            dialog=DialogAsker(self._show_choose),
            presence=self.router.presence,
        )
        (state_dir / "hub-token").write_text("hub-token", encoding="ascii")
        self._notifier = Notifier(HOST, 1, state_dir / "hub-token", send=RecordingHub())
        self.manager = SessionManager(
            ManagerDeps(
                store=SessionStore(state_dir / "agents.json"),
                adapter=ClaudeAdapter(FakeClientFactory(self._ask_once)),
                approver=self.router,
                notifier=self._notifier,
                find_transcript_cwd=lambda _: None,
                clock=time.time,
                repo_roots=(tmp_path,),
                bus=self.bus,
                questions=self.question_router,
            )
        )
        listen = ListenSpec(HOST, 0, state_dir / "token")
        self.server = DaemonServer(self.manager, listen, lambda: None, self.router)
        self._token_file = listen.token_file

    async def start(self) -> None:
        self.manager.load()
        await self.server.start()
        # A connected console bridge: subscribed, but that alone isn't a viewer (plan D8).
        self.console_bridge = self.bus.subscribe("console")

    async def close(self) -> None:
        self.console_bridge.close()
        await self.manager.stop_all()
        await self.server.close()
        await self._notifier.drain()

    async def call(self, op: str, **args: Any) -> Any:
        endpoint = DaemonEndpoint(HOST, self.server.port, read_token(self._token_file))
        return await call_daemon(endpoint, op, args)

    def subscribe(self, client: str = "console"):
        """The real client's event stream; aclose() it when done."""
        endpoint = DaemonEndpoint(HOST, self.server.port, read_token(self._token_file))
        return subscribe(endpoint, client)

    async def raw_reply(self, op: str, args: dict[str, Any]) -> dict[str, Any]:
        """One request line that skips the client's own checks; the daemon's reply."""
        reader, writer = await asyncio.open_connection(HOST, self.server.port)
        line = {"op": op, "args": args, "token": read_token(self._token_file)}
        writer.write(json.dumps(line).encode() + b"\n")
        await writer.drain()
        try:
            return json.loads(await reader.readline())
        finally:
            writer.close()

    async def next_decision(self) -> PermissionResult:
        return await asyncio.wait_for(self.decisions.get(), WAIT_S)

    async def set_presence(self, presence: str) -> None:
        """'fresh': a page reported open; 'lapsed': reported, then 90 s of silence; 'none'."""
        if presence != "none":
            await self.call("viewers", present=True)
        if presence == "lapsed":
            self.now += PRESENCE_TTL_S + 1

    async def next_approval(self) -> dict[str, Any]:
        return await asyncio.wait_for(self.approvals.get(), WAIT_S)

    async def next_question(self) -> dict[str, Any]:
        return await asyncio.wait_for(self.questions.get(), WAIT_S)

    def _publish(self, agent_id: str, turn_id: str | None, kind: str, payload: dict) -> None:
        queues = {
            "approval": self.approvals,
            "question": self.questions,
            "question_resolved": self.resolved_questions,
        }
        if kind in queues:
            queues[kind].put_nowait(payload)
        self.bus.publish(agent_id, turn_id, kind, payload)

    async def _show_dialog(self, title: str, text: str, *, timeout_s: float) -> bool:
        self.dialog_titles.append(title)
        if self.is_dialog_held:
            await self._hold_dialog()
        return self.dialog_answer

    async def _show_choose(self, title: str, question: str, options: list[str], **_) -> str | None:
        self.choose_titles.append(title)
        if self.is_dialog_held:
            await self._hold_dialog()
        return self.choose_answer

    async def _hold_dialog(self) -> None:
        """Stay open until closed (cancelled), then set dialog_closed."""
        try:
            await asyncio.Event().wait()
        finally:
            self.dialog_closed.set()

    async def _run_brief(self, argv: list[str]) -> None:
        self.brief_argvs.append(argv)

    async def _ask_once(self, client: FakeClient, prompt: str) -> None:
        """Ask can_use_tool once, as the session or a subagent, then end the turn."""
        session_id = client.options.session_id or client.options.resume
        client.emit(SystemMessage(subtype="init", data={"session_id": session_id}))
        context = ToolPermissionContext(
            tool_use_id="tu1", title=TOOL_TITLE, agent_id=self.subagent_id
        )
        tool_name, tool_input = self.tool_name, {"command": "git push"}
        if self.question_input is not None:
            tool_name, tool_input = "AskUserQuestion", self.question_input
        decision = await client.options.can_use_tool(tool_name, tool_input, context)
        self.decisions.put_nowait(decision)
        client.emit(assistant_text("done"))
        client.emit(result(session_id, "done"))
