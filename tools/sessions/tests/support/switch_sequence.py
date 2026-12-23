"""One seed of the randomized switch test: a real SessionManager, store and both keepers
over random agents (support.switch_agents), driven by random actions.
"""

import asyncio
from pathlib import Path
from types import SimpleNamespace

from signal_hub_notify import Notifier

from claude_sessions.agents import RoutingAdapter
from claude_sessions.config import Settings
from claude_sessions.daemon import ManagerDeps, SessionError, SessionManager
from claude_sessions.daemon.background import context as context_service
from claude_sessions.daemon.background import main_keeper as main_keeper_service
from claude_sessions.daemon.context import ContextKeeper
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.lifecycle import (
    MainKeeper,
    reload,
    restart_agent,
    switch,
    switch_model,
)
from claude_sessions.daemon.room_mark import Cause, RoomMark
from claude_sessions.daemon.session import Control, HoldPhase
from claude_sessions.daemon.tree import REGISTRY
from claude_sessions.ipc.ops import AgentRequest
from claude_sessions.ipc.ops.agents import ensure_main
from claude_sessions.models import ModelRefused, Source, source_of
from support.fakes import FakeApprover, RecordingHub
from support.switch_agents import RandomAdapter, World
from support.switch_invariants import SwitchChecks
from support.switch_runtime import CheckedStore, clear_agent, eager_launch
from support.switching import TARGET

ACTIONS = (
    ("switch", 22), ("send", 8), ("stop_and_send", 2), ("wait", 2), ("interrupt", 4),
    ("interrupt_twice", 2), ("stop", 2), ("stop_resume", 1), ("restart", 2), ("close", 1),
    ("clear", 1), ("compact", 1), ("set_model", 2), ("reload", 1), ("ensure_main", 2),
    ("resume_old", 2), ("context_full", 1), ("other_launch", 3), ("owner_reads", 1),
    ("crash", 1), ("shutdown", 1),
)  # fmt: skip
PAUSES_S = (0, 0, 0, 0.01, 1, 20, 700)
MET: set[tuple[str, str]] = set()
MUST_MEET = ("stop", "close", "shutdown", "crash", "send", "interrupt", "other_launch")


class Sequence(SwitchChecks):
    """One seed run to its end."""

    def __init__(self, seed: int, folder: Path) -> None:
        self.world = World(seed)
        self.rng = self.world.rng
        self.folder = folder
        self.repo = folder / "Demo"
        self.repo.mkdir(parents=True)
        self.file = folder / "agents.json"
        self.bus: EventBus | None = None
        self.manager: SessionManager | None = None
        self.hub = RecordingHub()
        self.agent = ""
        self.cwds: dict[str, Path] = {}
        self.sent: dict[str, str | None] = {}  # message -> its turn id
        self.dropped: set[str] = set()  # turn ids reported dropped
        self.marks: dict[str, RoomMark | None] = {}
        self.history: list[str] = []
        self.message_count = 0
        self.old_ids: list[str] = []
        self.tasks: set[asyncio.Task] = set()
        self.services: list[asyncio.Task] = []
        self.is_over = False

    # The daemon

    async def start(self) -> None:
        loop = asyncio.get_running_loop()
        self.bus = EventBus()
        self.bus.add_observer(self._observe)
        adapters = {s: RandomAdapter(self.world, s) for s in (Source.CLAUDE, Source.LOCAL)}
        token = self.folder / "hub-token"
        token.write_text("t", encoding="ascii")
        deps = ManagerDeps(
            store=CheckedStore(self.file, self),
            adapter=RoutingAdapter(adapters),
            approver=FakeApprover(),
            notifier=Notifier("127.0.0.1", 1, token, send=self.hub),
            find_transcript_cwd=self.cwds.get,
            clock=lambda: 1_800_000_000 + loop.time(),
            repo_roots=(self.folder,),
            bus=self.bus,
        )
        self.manager = self.world.manager = SessionManager(deps)
        self.manager.load()
        settings = Settings(state_dir=self.folder / "state")
        for service, keeper in (
            (context_service, ContextKeeper(self.bus, self.manager, settings)),
            (main_keeper_service, MainKeeper(self.bus, self.manager, settings)),
        ):
            self.services.append(asyncio.create_task(service.run(self.bus, keeper)))
        await asyncio.sleep(0)

    def _observe(self, event: dict) -> None:
        if event["type"] == "dropped":
            self.dropped.update(event["turn_ids"])

    async def crash(self) -> None:
        """The daemon dies mid-everything and a new one loads the file."""
        old = self.manager
        old._deps.store.is_dead = True
        queued = {w.turn_id for s in old.all_sessions() for w in s._queue._waiting}
        current = asyncio.current_task()
        others = [task for task in asyncio.all_tasks() if task is not current]
        for task in others:
            task.cancel()
        await asyncio.wait(others)
        self.dropped |= queued  # Accepted limit: queued messages are lost in a crash.
        for process in self.world.sessions:
            process.is_gone = True  # The processes die with the daemon.
        self.forget_unaccepted()
        for module_state in (switch._tasks, reload._deferred, reload._pending, self.tasks):
            module_state.clear()
        self.services.clear()
        await self.start()

    def forget_unaccepted(self) -> None:
        """A send cut off before the daemon answered was never accepted."""
        self.sent = {text: turn_id for text, turn_id in self.sent.items() if turn_id}

    async def set_up(self) -> None:
        """Main or a manager on Claude, sometimes adopted or marked, idle."""
        await self.start()
        request = AgentRequest(repo=str(self.repo), prompt="hello", name="main")
        if self.rng.random() < 0.1:
            conversation = f"0000-{self.rng.randrange(10**9)}"
            self.cwds[conversation] = self.repo
            self.world.sources[conversation] = Source.CLAUDE
            made = await self._try(self.manager.resume(conversation, "adopted"))
        elif self.rng.random() < 0.5:
            made = await self._try(self.manager.ensure_main(request))
        else:
            made = await self._try(self.manager.create_manager(request))
        if made is None:
            return
        self.agent = made["id"]
        session = self.manager.session(self.agent)
        if self.rng.random() < 0.3:
            session.record.add_mark(RoomMark(Cause.UNKNOWN_HISTORY, None, at=0.0))
        if self.rng.random() < 0.15:  # A subagent an earlier process left running.
            REGISTRY.nodes(session)
            call = {"type": "tool_use", "agent": self.agent, "name": "Agent"}
            REGISTRY.apply({**call, "tool_use_id": "toolu_old", "input": {}})
            REGISTRY._entries[self.agent]["toolu_old"]["seen_at"] = 0.0
        await asyncio.sleep(1000)

    async def _try(self, work) -> object:
        """Run one call; a refusal is fine, anything else is a bug."""
        try:
            return await work
        except (SessionError, ModelRefused):
            return None
        except RuntimeError as error:
            if str(error) != "can't open":  # The fake's own refusal to start.
                raise
            return None

    # The actions

    def spawn(self, work, name: str = "action") -> None:
        task = asyncio.create_task(self._try(work), name=name)
        self.tasks.add(task)

    def message(self, prefix: str = "m") -> str:
        self.message_count += 1
        text = f"{prefix}-{self.message_count}"
        self.sent[text] = None
        return text

    async def _send(self, text: str, interrupt: bool) -> None:
        try:
            reply = await self.manager.send(self.agent, text, interrupt)
        except (SessionError, ModelRefused):
            del self.sent[text]  # Refused, so never accepted.
            return
        self.sent[text] = reply["turn_id"]

    async def act(self, name: str) -> None:
        manager, agent, rng = self.manager, self.agent, self.rng
        session = manager.session(agent)
        record = session.record
        if session.hold is not None:  # Which action met which phase of a switch.
            MET.add((name, session.hold.phase.value))
        self.old_ids.append(record.claude_session_id)
        here = source_of(record.model)
        if name == "switch":
            model = TARGET if here is Source.CLAUDE else "sonnet"
            self.spawn(switch_model(manager, agent, model))
        elif name in ("send", "stop_and_send"):
            self.spawn(self._send(self.message(), name == "stop_and_send"))
        elif name == "wait":
            self.spawn(self._send(self.message("[Signal wait] w"), False))
        elif name in ("interrupt", "interrupt_twice"):
            self.spawn(manager.interrupt(agent))
            if name == "interrupt_twice":
                self.spawn(manager.interrupt(agent))
        elif name in ("stop", "stop_resume"):
            self.spawn(manager.stop(agent), "stops")
            if name == "stop_resume":
                self.spawn(manager.resume(agent, "again"))
        elif name == "restart":
            self.spawn(restart_agent(manager, agent))
        elif name == "close" and record.role.value != "main":
            self.spawn(manager.remove(agent), "stops")
        elif name == "clear":
            self.spawn(clear_agent(agent))
        elif name == "compact":
            self.spawn(session.control(Control.COMPACT))
        elif name == "set_model":
            self.spawn(session.set_model("opus" if here is Source.CLAUDE else TARGET))
        elif name == "reload":
            self.spawn(reload.reload_agents(manager, poll_s=30))
        elif name == "ensure_main":
            context = SimpleNamespace(manager=manager)
            self.spawn(ensure_main.handle(context, {"repo": str(self.repo)}))
        elif name == "resume_old":
            conversation = rng.choice(self.old_ids)
            # Claude's transcripts are what a lookup by id finds; a local one is U3b's.
            if self.world.sources.get(conversation) is Source.CLAUDE:
                self.cwds[conversation] = self.repo
            self.spawn(manager.resume(conversation, "old one"))
        elif name == "context_full":
            self.bus.publish(agent, None, "ctx", {"tokens": 900, "window": 1000, "pct": 90.0})
            record.ctx_pct = 90.0 if session.hold is None else record.ctx_pct
        elif name == "other_launch":
            self.spawn(eager_launch(session))
        elif name == "owner_reads":
            manager.note_interaction(agent, is_owner_message=True)
        elif name == "crash":
            await self.crash()
        elif name == "shutdown":
            # As the daemon: requests in flight end before the agents are stopped. A stop or
            # remove is left to finish, since cancelling one says nothing about a switch.
            cut = [task for task in self.tasks if task.get_name() != "stops"]
            for task in cut:
                task.cancel()
            await asyncio.gather(*cut, return_exceptions=True)
            self.forget_unaccepted()
            await manager.stop_all()
            self.is_over = True

    async def go(self) -> None:
        await self.set_up()
        if not self.agent:
            return
        names, weights = zip(*ACTIONS, strict=True)
        for _ in range(self.rng.randrange(5, 26)):
            if self.is_over or not any(
                s.record.id == self.agent for s in self.manager.all_sessions()
            ):
                break
            name = self.rng.choices(names, weights)[0]
            if self.rng.random() < 0.3 and await self.aim():
                name = self.rng.choice(MUST_MEET)
            if self.agent not in self.manager.by_id():  # Removed while we waited.
                break
            self.history.append(name)
            await self.act(name)
            for _ in range(self.rng.choice((0, 0, 1, 2, 3, 5, 8, 13))):
                await asyncio.sleep(0)
            if pause := self.rng.choice(PAUSES_S):
                await asyncio.sleep(pause)
            self.check()
        await self.settle()
        await self.check_end()

    async def aim(self) -> bool:
        """Hold the next action until a switch is going back: too short to hit by chance."""
        session = self.manager.session(self.agent)
        for _ in range(2000):
            if session.hold is None:
                return False
            if session.hold.phase is HoldPhase.RETURNING:
                return True
            await asyncio.sleep(0.001)
        return False

    async def settle(self) -> None:
        """Let every limit pass, then stop turns that say nothing until no queue moves."""
        await asyncio.sleep(3 * 3600)
        for _ in range(60):
            busy = [s for s in self.manager.all_sessions() if s.is_live and s.queued_count]
            if not busy:
                return
            for session in busy:
                await self._try(session.interrupt())
            await asyncio.sleep(1000)
