"""Shared fakes for the sessions tests: a scripted SDK client, a fake agent adapter,
a gated approver and a recording hub.

Nothing here starts a CLI or reaches the network. FakeClient implements the
agents.claude.SessionClient protocol and emits real claude_agent_sdk message
objects, so the Claude adapter's real translator and can_use_tool wrapper run
in the tests. FakeAdapter is an agent with no SDK at all: it emits
agent-neutral events directly, to show the daemon needs nothing Claude-specific;
its `reply` decides which events answer each prompt (streamed deltas, a failed turn).
"""

import asyncio
import json
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ResultMessage,
    SystemMessage,
    TextBlock,
    ToolPermissionContext,
)
from signal_hub_notify import HubNote

from claude_sessions.agents import (
    REQUIRED_CAPABILITIES,
    AgentEvent,
    AssistantText,
    CallLogger,
    Capability,
    Compacted,
    LaunchSpec,
    QuestionAsker,
    SessionIdentified,
    ToolCallDecider,
    TurnEnded,
    session_commands,
)
from claude_sessions.approvals import ApprovalRequest

_END = object()
# What a FakeAgentSession's compact reports.
COMPACT_PRE_TOKENS = 1000
COMPACT_POST_TOKENS = 100

RECORDINGS = Path(__file__).parent / "recordings"
# s01's get_server_info() recording: what a FakeClient reports as its initialize response.
SERVER_INFO = json.loads((RECORDINGS / "server_info.json").read_text(encoding="utf-8"))
# A model FakeClient.set_model refuses, as the CLI refuses one it doesn't know.
UNKNOWN_MODEL = "not-a-real-model"
# The session commands a FakeAgentSession can do: it never reports context use, so no /context.
FAKE_SESSION_COMMANDS = frozenset({"clear", "compact", "model", "stop", "cost", "help"})

# What a FakeClient does with each prompt: script(client, prompt).
Script = Callable[["FakeClient", str], Awaitable[None]]
# What a FakeAgentSession emits for each prompt: reply(prompt, session_id).
Reply = Callable[[str, str], list[AgentEvent]]


def assistant_text(text: str, parent_tool_use_id: str | None = None) -> AssistantMessage:
    """An assistant message with one text block."""
    return AssistantMessage(
        content=[TextBlock(text=text)], model="sonnet", parent_tool_use_id=parent_tool_use_id
    )


def result(session_id: str, text: str = "", cost: float = 0.01, subtype: str = "success"):
    """A ResultMessage ending a turn."""
    return ResultMessage(
        subtype=subtype,
        duration_ms=5,
        duration_api_ms=4,
        is_error=subtype != "success",
        num_turns=1,
        session_id=session_id,
        total_cost_usd=cost,
        result=text,
    )


async def reply_with_echo(client: "FakeClient", prompt: str) -> None:
    """Default script: init message, then "echo: <prompt>" and a result."""
    session_id = client.options.session_id or client.options.resume
    client.emit(SystemMessage(subtype="init", data={"session_id": session_id}))
    reply = "pong" if "pong" in prompt else f"echo: {prompt}"
    client.emit(assistant_text(reply))
    client.emit(result(session_id, reply, cost=0.01 * len(client.queries)))


class FakeClient:
    """A scripted stand-in for ClaudeSDKClient."""

    def __init__(self, options: ClaudeAgentOptions, script: Script) -> None:
        self.options = options
        self.queries: list[str] = []
        # Every model set_model accepted, in order.
        self.models: list[str | None] = []
        self.is_connected = False
        self.is_disconnected = False
        self._script = script
        self._messages: asyncio.Queue[Any] = asyncio.Queue()
        self._tasks: set[asyncio.Task[None]] = set()

    async def connect(self) -> None:
        self.is_connected = True

    async def query(self, prompt: str) -> None:
        self.queries.append(prompt)
        task = asyncio.create_task(self._script(self, prompt))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def receive_messages(self):
        while (message := await self._messages.get()) is not _END:
            yield message

    async def interrupt(self) -> None:
        """Not used by the daemon yet; present to satisfy the protocol."""

    async def set_permission_mode(self, mode: str) -> None:
        """Not used by the daemon yet; present to satisfy the protocol."""

    async def set_model(self, model: str | None = None) -> None:
        """Accept the model, or refuse UNKNOWN_MODEL with the CLI's error (s01 item 6)."""
        if model == UNKNOWN_MODEL:
            raise Exception(f"Model '{model}' not found")
        self.models.append(model)

    async def get_server_info(self) -> dict[str, Any] | None:
        """s01's recorded initialize response once connected, else None (as the SDK)."""
        return SERVER_INFO if self.is_connected else None

    async def disconnect(self) -> None:
        self.is_disconnected = True
        self.end_stream()

    def emit(self, message: Any) -> None:
        """Queue one message for the session's reader."""
        self._messages.put_nowait(message)

    def end_stream(self) -> None:
        """End receive_messages, as when the CLI process exits."""
        self._messages.put_nowait(_END)

    async def ask_permission(self, tool_name: str, tool_input: dict[str, Any], title: str):
        """Call the session's can_use_tool the way the SDK does for a prompted tool call."""
        context = ToolPermissionContext(tool_use_id="tu1", title=title)
        return await self.options.can_use_tool(tool_name, tool_input, context)


class FakeClientFactory:
    """Builds FakeClients with one script and remembers them."""

    def __init__(self, script: Script = reply_with_echo) -> None:
        self.script = script
        self.clients: list[FakeClient] = []

    def __call__(self, options: ClaudeAgentOptions) -> FakeClient:
        client = FakeClient(options, self.script)
        self.clients.append(client)
        return client


def fake_reply(prompt: str, session_id: str) -> list[AgentEvent]:
    """Default reply: "fake: <prompt>" and a successful turn end."""
    reply = f"fake: {prompt}"
    return [AssistantText(reply), TurnEnded(session_id, reply, False, None, 0.5)]


class FakeAgentSession:
    """An AgentSession that answers each prompt with reply's events (fake_reply by default)."""

    def __init__(self, spec: LaunchSpec, reply: Reply = fake_reply) -> None:
        self.spec = spec
        # Clear it to keep start() waiting; send() before start() is done fails, as Claude's does.
        self.may_start = asyncio.Event()
        self.may_start.set()
        self.is_started = False
        self.start_error: Exception | None = None
        # Clear it to keep send() from finishing.
        self.may_send = asyncio.Event()
        self.may_send.set()
        self.send_error: Exception | None = None
        self.reply = reply
        # The conversation's id; a clear starts a new one, as Claude's does.
        self.session_id = spec.session_id or spec.resume
        self.prompts: list[str] = []
        # "compact" and "clear", in the order they were asked for.
        self.controls: list[str] = []
        self.interrupts = 0
        self.interrupt_error: Exception | None = None
        self.is_closed = False
        self._events: asyncio.Queue[Any] = asyncio.Queue()

    async def start(self) -> None:
        await self.may_start.wait()
        if self.start_error is not None:
            raise self.start_error
        self.is_started = True
        self._events.put_nowait(SessionIdentified(self.session_id))

    async def send(self, prompt: str) -> None:
        if not self.is_started:
            raise RuntimeError("Not connected. Call connect() first.")
        await self.may_send.wait()
        if self.send_error is not None:
            raise self.send_error
        self.prompts.append(prompt)
        for event in self.reply(prompt, self.session_id):
            self._events.put_nowait(event)

    async def events(self):
        while (event := await self._events.get()) is not _END:
            yield event

    async def interrupt(self) -> None:
        """End the turn as Claude's does (a failed TurnEnded), or raise interrupt_error."""
        self.interrupts += 1
        if self.interrupt_error is not None:
            raise self.interrupt_error
        self._events.put_nowait(TurnEnded(self.session_id, "", True, "interrupted", None))

    async def compact(self) -> None:
        """Compact as Claude's /compact does: a manual boundary, then an empty turn end."""
        self.controls.append("compact")
        self._events.put_nowait(Compacted("manual", COMPACT_PRE_TOKENS, COMPACT_POST_TOKENS))
        self._events.put_nowait(TurnEnded(self.session_id, "", False, None, None))

    async def clear(self) -> None:
        """Clear as Claude's /clear does: a new session id, then an empty turn end."""
        self.controls.append("clear")
        self.session_id = str(uuid.uuid4())
        self._events.put_nowait(SessionIdentified(self.session_id))
        self._events.put_nowait(TurnEnded(self.session_id, "", False, None, None))

    async def set_permission_mode(self, mode: str) -> None:
        """Unused; the protocol needs it."""

    async def set_model(self, model: str) -> None:
        """Accept any model."""

    async def commands(self):
        """Every session command, /context unsupported (see FAKE_SESSION_COMMANDS)."""
        return session_commands(FakeAdapter.name, FAKE_SESSION_COMMANDS)

    def die(self) -> None:
        """End the event stream as a crashed CLI does, without the daemon closing it."""
        self._events.put_nowait(_END)

    async def close(self) -> None:
        self.is_closed = True
        self._events.put_nowait(_END)


class FakeAdapter:
    """An AgentAdapter with no SDK behind it; remembers the sessions it opened.

    Tests may swap `reply`; sessions opened afterwards use it.
    """

    name = "fake"

    def __init__(self, capabilities: frozenset[Capability] = REQUIRED_CAPABILITIES) -> None:
        self.capabilities = capabilities
        self.reply: Reply = fake_reply
        # Called with every session opened from then on, before the daemon starts it.
        self.on_open: Callable[[FakeAgentSession], None] = lambda session: None
        self.sessions: list[FakeAgentSession] = []

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> FakeAgentSession:
        session = FakeAgentSession(spec, self.reply)
        self.sessions.append(session)
        self.on_open(session)
        return session


class FakeApprover:
    """Records requests; answers `answer` once `release` is set (set by default)."""

    def __init__(self, answer: bool = True) -> None:
        self.answer = answer
        self.requests: list[ApprovalRequest] = []
        self.release = asyncio.Event()
        self.release.set()

    async def approve(self, request: ApprovalRequest) -> bool:
        self.requests.append(request)
        request.on_shown()  # As DialogApprover does when its dialog appears.
        await self.release.wait()
        return self.answer


class RecordingHub:
    """A fake send_to_hub that records notes, or raises `error` when set."""

    def __init__(self) -> None:
        self.notes: list[HubNote] = []
        self.error: Exception | None = None

    async def __call__(self, host: str, port: int, note: HubNote, token: str) -> str:
        assert token, "notes must carry the hub's token"
        if self.error is not None:
            raise self.error
        self.notes.append(note)
        return f"m{len(self.notes)}"
