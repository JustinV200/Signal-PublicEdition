"""StubAdapter: a deterministic stand-in agent, so room proofs spend no plan usage.

It never starts a CLI or calls a model. Each prompt gets one fake Read tool call and a
three-line reply naming the room mode and which tools the mode's limits allow, so a proof
can see the limits without a real agent. It never asks the owner (it never calls `decide`);
an ask starting `stub ask: ` makes it ask the room member a question.
Chosen by SIGNAL_SESSIONS_STUB_AGENT (select.py), never on the real state folder.
"""

import asyncio
import json
import uuid
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from claude_sessions.agents.adapter import (
    CallLogger,
    LaunchSpec,
    Question,
    QuestionAsker,
    QuestionOption,
    ToolCallDecider,
)
from claude_sessions.agents.capabilities import REQUIRED_CAPABILITIES, Capability
from claude_sessions.agents.commands import CommandInfo, session_commands
from claude_sessions.agents.events import (
    AgentEvent,
    AssistantText,
    Compacted,
    SessionIdentified,
    ToolUse,
    TurnEnded,
)
from claude_sessions.roles import (
    ASK_TOOL,
    READ_ONLY_AGENT,
    ROOM_REQUEST_ROLE,
    SHELL_PICK,
    SHELL_TOOLS,
    RoomPolicy,
    is_inside_folder,
    limits_for,
    room_limits,
)

# The session commands the stub can do (it reports no context use, so no /context).
STUB_SESSION_COMMANDS = frozenset({"clear", "compact", "model", "stop", "cost", "help"})
# The tools its reply reports on, in order, and the cut-off for the echoed last line.
REPORTED_TOOLS = ("Read", "Write", "Shell", "Agent")
LAST_LINE_MAX_CHARS = 200
MAX_LISTED_FILES = 200
FIRST_LINE_MAX_CHARS = 80
_END = object()
# A proof asks the stub to answer with given text, or to ask the member a question: the prompt's
# own ask starts with SAY, or is QUESTION `<question>|<option>|<option>`. The history a prompt
# carries is never obeyed, or one scripted ask would script every later one.
ASK = '"ask": '
SAY = "stub say: "
QUESTION = "stub ask: "
# A prompt holding this JSON key is answered with its value, so a proof sees what came back.
ECHO = '"request_results": '


def _verdict(spec: LaunchSpec, tool: str) -> str:
    """ "allowed" or "refused" for a tool under the spec's limits (and the room folder)."""
    try:
        limits = room_limits(spec.room) if spec.room is not None else limits_for(spec.role)
    except ValueError:
        return "refused"
    # "Shell" stands for both shells.
    names = SHELL_TOOLS if tool == SHELL_PICK else (tool,)
    is_allowed = all(limits.is_allowed(name) for name in names)
    if is_allowed and spec.room is not None:
        # The probe's path is the folder itself, which is always inside it.
        is_allowed = is_inside_folder(tool, {"file_path": str(spec.cwd)}, spec.room.folder)
    return "allowed" if is_allowed else "refused"


def _folder_report(cwd: Path) -> list[str]:
    """What a read-only request can see: the file list and the first file's first line."""
    files = sorted(path.relative_to(cwd).as_posix() for path in cwd.rglob("*") if path.is_file())
    lines = [f"files: {', '.join(files[:MAX_LISTED_FILES])}"]
    if files:
        first = (cwd / files[0]).read_text(encoding="utf-8", errors="replace").splitlines()
        lines.append(f"first line of {files[0]}: {(first or [''])[0][:FIRST_LINE_MAX_CHARS]}")
    return lines


def _scripted(prompt: str) -> str | None:
    """The text a proof asked for, or None."""
    decode = json.JSONDecoder().raw_decode
    if ECHO in prompt:
        return f"results: {json.dumps(decode(prompt, prompt.index(ECHO) + len(ECHO))[0])}"
    text = _own_ask(prompt)
    return text.removeprefix(SAY) if text.startswith(SAY) else None


def _own_ask(prompt: str) -> str:
    """The text of the ask the prompt is for; "" when it carries none."""
    if ASK not in prompt:
        return ""
    return json.JSONDecoder().raw_decode(prompt, prompt.index(ASK) + len(ASK))[0]["text"]


def stub_reply(spec: LaunchSpec, prompt: str) -> str:
    """The stub's three-line reply to a prompt, deterministic for the same spec and prompt.

    A read-only room request gets two more lines from `_folder_report`. A prompt whose ask says
    `stub say: ` text, or that carries request results, gets those instead (see `_scripted`).
    """
    if (scripted := _scripted(prompt)) is not None:
        return scripted
    room: RoomPolicy | None = spec.room
    lines = [line.strip() for line in prompt.splitlines() if line.strip()]
    last = (lines[-1] if lines else "")[:LAST_LINE_MAX_CHARS]
    verdicts = ", ".join(f"{tool}: {_verdict(spec, tool)}" for tool in REPORTED_TOOLS)
    reply = [f"stub agent (mode {room.mode if room else 'none'})", verdicts, f"last line: {last}"]
    if spec.role == ROOM_REQUEST_ROLE and room is not None and room.mode == READ_ONLY_AGENT:
        reply += _folder_report(Path(spec.cwd))
    return "\n".join(reply)


def _question(spec: LaunchSpec, prompt: str) -> Question | None:
    """The question a proof asked the stub to ask, where the run's limits let it ask."""
    asked = _own_ask(prompt)
    if not asked.startswith(QUESTION):
        return None
    if spec.room is None or not room_limits(spec.room).is_allowed(ASK_TOOL):
        return None
    text, *options = asked.removeprefix(QUESTION).split("|")
    return Question(text, "", tuple(QuestionOption(o, "") for o in options), False, None)


class StubSession:
    """An AgentSession that answers each prompt with stub_reply."""

    def __init__(
        self, spec: LaunchSpec, delay_s: float = 0.0, ask: QuestionAsker | None = None
    ) -> None:
        self.spec = spec
        self._ask = ask
        self._delay_s = delay_s
        self._answering: asyncio.Task[None] | None = None
        self.session_id = spec.session_id or spec.resume or str(uuid.uuid4())
        self._tool_calls = 0
        self._events: asyncio.Queue[Any] = asyncio.Queue()

    async def start(self) -> None:
        self._events.put_nowait(SessionIdentified(self.session_id))

    async def send(self, prompt: str) -> None:
        """The answer, after the delay and any question asked."""
        if self._delay_s <= 0 and _question(self.spec, prompt) is None:
            self._answer(prompt)
        else:
            self._answering = asyncio.create_task(self._answer_later(prompt))

    async def _answer_later(self, prompt: str) -> None:
        await asyncio.sleep(self._delay_s)
        question = _question(self.spec, prompt)
        if question is None or self._ask is None:
            self._answer(prompt)
        else:
            answers = await self._ask((question,))
            self._answer(prompt, f"stub answers: {json.dumps(answers)}")

    def _answer(self, prompt: str, reply: str | None = None) -> None:
        """One fake Read of <cwd>/chat.md, then the reply and the turn end."""
        self._tool_calls += 1
        path = str(Path(self.spec.cwd) / "chat.md")
        reply = reply or stub_reply(self.spec, prompt)
        for event in (
            ToolUse(f"stub-{self._tool_calls}", "Read", {"file_path": path}),
            AssistantText(reply),
            TurnEnded(self.session_id, reply, False, None, 0.0),
        ):
            self._events.put_nowait(event)

    async def events(self) -> AsyncIterator[AgentEvent]:
        while (event := await self._events.get()) is not _END:
            yield event

    async def interrupt(self) -> None:
        self._stop_answering()
        self._events.put_nowait(TurnEnded(self.session_id, "", True, "interrupted", None))

    async def compact(self) -> None:
        self._events.put_nowait(Compacted("manual", None, None))
        self._events.put_nowait(TurnEnded(self.session_id, "", False, None, None))

    async def clear(self) -> None:
        self.session_id = str(uuid.uuid4())
        self._events.put_nowait(SessionIdentified(self.session_id))
        self._events.put_nowait(TurnEnded(self.session_id, "", False, None, None))

    async def set_permission_mode(self, mode: str) -> None:
        """Nothing to change: the stub asks no one."""

    async def set_model(self, model: str) -> None:
        """Accept any model."""

    async def commands(self) -> list[CommandInfo]:
        return session_commands(StubAdapter.name, STUB_SESSION_COMMANDS)

    def _stop_answering(self) -> None:
        if self._answering is not None:
            self._answering.cancel()

    async def close(self) -> None:
        self._stop_answering()
        self._events.put_nowait(_END)


class StubAdapter:
    """An AgentAdapter with no agent behind it (see the module doc)."""

    name = "stub"
    capabilities: frozenset[Capability] = REQUIRED_CAPABILITIES
    # No model is called, so the usage guard lets its agents start (daemon.usage_guard).
    spends_usage = False

    def __init__(self, delay_s: float = 0.0) -> None:
        """Wait delay_s before each answer (proofs use it to catch a run still working)."""
        self._delay_s = delay_s

    def open(
        self,
        spec: LaunchSpec,
        decide: ToolCallDecider,
        ask: QuestionAsker,
        log_call: CallLogger | None = None,
    ) -> StubSession:
        """A stub session for spec; nothing runs until its start()."""
        return StubSession(spec, self._delay_s, ask)
