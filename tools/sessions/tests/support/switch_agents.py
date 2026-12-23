"""Agents that misbehave as a seed says, for the randomized switch test.

Each launch and each turn draws what goes wrong: the start refused or raising, an exit, an
error turn (after error text, as Claude's), silence, an answer then an exit, an approval
before any event, events while closing, a close that hangs. Every process records what the
daemon must hold to: whose it is, its conversation, and whether it answered in time.
"""

import asyncio
import random

from claude_sessions.agents import (
    AssistantText,
    ContextUsage,
    LaunchSpec,
    SessionIdentified,
    TextDelta,
    ToolCall,
    ToolUse,
    TurnEnded,
)
from claude_sessions.daemon.context import NEW_MODEL_PROMPT, NOTES_REQUEST
from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.models import Source
from support.fakes import FakeAdapter
from support.switching import SwitchSession

# (behaviour, weight) for a new model's first turn; the rest of the turns are mostly good.
FIRST_TURNS = (
    ("delta", 5), ("tool", 2), ("good", 3), ("approval", 1), ("error", 2), ("error_text", 2),
    ("silent", 2), ("delta_silent", 1), ("exit", 2), ("answer_exit", 1),
)  # fmt: skip
NOTES_TURNS = (
    ("notes", 14), ("empty", 1), ("error", 1), ("exit", 1), ("subagent", 1), ("silent", 1),
    ("new_turn", 1),
)  # fmt: skip
TURNS = (("good", 20), ("error", 1), ("silent", 1), ("exit", 1), ("delta", 1))
DELAYS_S = (0, 0, 0, 0.01, 1, 30, 400, 900)
ANSWERS = ("delta", "tool", "good", "approval", "delta_silent", "answer_exit")


def draw(rng: random.Random, weighted: tuple) -> str:
    names, weights = zip(*weighted, strict=True)
    return rng.choices(names, weights)[0]


class World:
    """What every process of one sequence did, and what the checks read."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.sessions: list[RandomSession] = []
        self.sources: dict[str, Source] = {}  # Conversation id -> whose it is.
        self.switched: set[str] = set()  # Conversations a switch started.
        self.answered: set[str] = set()  # Those of them that answered before any close.
        self.prompts: list[str] = []  # Every prompt any process was given.
        self.violations: list[str] = []
        self.manager = None
        self.calls = 0

    def live(self) -> list["RandomSession"]:
        return [one for one in self.sessions if not one.is_gone]


class RandomSession(SwitchSession):
    """One process of a random agent."""

    def __init__(self, world: World, source: Source, spec: LaunchSpec, hold) -> None:
        super().__init__(spec, lambda prompt, session_id: [])
        rng = world.rng
        self.world, self.source = world, source
        self.agent_id = spec.agent_id
        self.is_switch = hold is not None
        self.is_closing = False
        self.has_answered = False
        self._turns: set[asyncio.Task] = set()
        if self.is_switch and source is Source.LOCAL and rng.random() < 0.5:
            self.session_id = f"local-own-{len(world.sessions)}"  # A local agent mints its own.
        self._claim(self.session_id)
        if rng.random() < 0.06:
            self.start_error = RuntimeError("won't start")
        self.close_hangs = rng.random() < 0.03
        if rng.random() < 0.2:  # Things said while it is being closed.
            late = [
                TextDelta("late", "late"),
                SessionIdentified(f"late-{len(world.sessions)}"),
                ContextUsage(990, 1000),
                TurnEnded(self.session_id, "", rng.random() < 0.5, "closing", None),
            ]
            self.during_close = rng.sample(late, rng.randrange(1, 4))

    def _claim(self, conversation: str) -> None:
        self.world.sources.setdefault(conversation, self.source)
        if self.is_switch:
            self.world.switched.add(conversation)
            if self.has_answered:  # A clear's new conversation is the same moved agent's.
                self.world.answered.add(conversation)

    def _answer(self) -> None:
        if not self.is_closing:
            self.has_answered = True
            if self.is_switch:
                self.world.answered.add(self.session_id)

    async def send(self, prompt: str) -> None:
        self.prompts.append(prompt)
        self.world.prompts.append(prompt)
        rng = self.world.rng
        if prompt == NOTES_REQUEST:
            kind = draw(rng, NOTES_TURNS)
        elif prompt.startswith(NEW_MODEL_PROMPT[:40]):
            kind = draw(rng, FIRST_TURNS)
        else:
            kind = draw(rng, TURNS)
        task = asyncio.create_task(self._turn(kind, rng.choice(DELAYS_S)))
        self._turns.add(task)
        task.add_done_callback(self._turns.discard)

    async def _turn(self, kind: str, delay: float) -> None:
        await asyncio.sleep(delay)
        if self.is_gone or self.is_closing:
            return
        sid = self.session_id
        good = TurnEnded(sid, "done", False, None, None)
        bad = TurnEnded(sid, "", True, "boom", None)
        if kind in ANSWERS:
            self._answer()
        if kind == "approval":
            await self.decide(ToolCall("Bash", {"command": "ls"}, None))
            self.emit(good)
        elif kind == "good":
            self.emit(AssistantText("done"), good)
        elif kind == "delta":
            self.emit(TextDelta("m", "hi"), good)
        elif kind == "tool":
            self.emit(ToolUse("tu", "Read", {}), good)
        elif kind == "delta_silent":
            self.emit(TextDelta("m", "hi"))
        elif kind == "notes":
            self.emit(AssistantText("the notes"), good)
        elif kind == "empty":
            self.emit(good)
        elif kind == "error":
            self.emit(bad)
        elif kind == "error_text":
            self.emit(AssistantText("You've hit your weekly limit"), bad)
        elif kind == "exit":
            self.die()
        elif kind == "answer_exit":
            self.emit(TextDelta("m", "hi"))
            self.die()
        elif kind == "new_turn":  # Notes written, then a turn the agent starts itself.
            self.emit(AssistantText("the notes"), good, AssistantText("and one more thing"))
        elif kind == "subagent":
            call = {"type": "tool_use", "agent": self.agent_id, "name": "Agent"}
            REGISTRY.apply({**call, "tool_use_id": "toolu_new", "input": {"description": "x"}})
            self.emit(AssistantText("the notes"), good)
            await asyncio.sleep(1)
            done = {"type": "subagent_status", "agent": self.agent_id, "summary": ""}
            REGISTRY.apply({**done, "tool_use_id": "toolu_new", "status": "completed"})

    async def clear(self) -> None:
        await super().clear()
        self._claim(self.session_id)

    async def interrupt(self) -> None:
        for task in self._turns:
            task.cancel()
        await super().interrupt()

    async def close(self) -> None:
        self.is_closing = True
        for event in self.during_close:  # The conversation a late id names is this one's.
            if isinstance(event, SessionIdentified):
                self._claim(event.session_id)
                self.session_id = event.session_id  # The process is on it from here.
        try:
            await asyncio.sleep(self.world.rng.choice((0, 0.01, 1, 5)))
            await super().close()
        finally:
            self.is_gone = True  # A close that hit its limit leaves the process behind.


class RandomAdapter(FakeAdapter):
    """Opens RandomSessions of one source, and checks who may open one."""

    def __init__(self, world: World, source: Source) -> None:
        super().__init__()
        self.world, self.source = world, source

    def open(self, spec, decide, ask, log_call=None) -> RandomSession:
        world = self.world
        session = world.manager.session(spec.agent_id)
        hold = session.hold
        if hold is not None:
            is_the_switch = hold.outcome is not None and not hold.outcome.done()
            if not is_the_switch or hold.awaiting is not None or hold.is_over:
                world.violations.append(f"{spec.agent_id}: a process started during a switch")
        conversation = spec.session_id or spec.resume
        if world.sources.get(conversation, self.source) is not self.source:
            world.violations.append(f"{self.source} resumed {conversation}, another's")
        if world.rng.random() < 0.05:
            raise RuntimeError("can't open")
        if any(one.agent_id == spec.agent_id for one in world.live()):
            world.violations.append(f"{spec.agent_id} has two processes")
        if any(one.session_id == conversation for one in world.live()):
            world.violations.append(f"two processes on {conversation}")
        opened = RandomSession(world, self.source, spec, hold)
        opened.decide, opened.ask = decide, ask
        world.sessions.append(opened)
        return opened
