"""One seed of the randomized named manager test: a real SessionManager and store over two fake
agents whose turns take time, driven by random actions of the owner and random crashes.
"""

import asyncio
import random
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from signal_hub_notify import Notifier

from claude_sessions.agents import RoutingAdapter
from claude_sessions.daemon import ManagerDeps, SessionError, SessionManager
from claude_sessions.daemon.events import EventBus
from claude_sessions.daemon.lifecycle import reload, switch
from claude_sessions.daemon.named import open_named, switch_named
from claude_sessions.daemon.named.old_chat import OLD_CHAT_WORDS
from claude_sessions.ipc.ops.agents import restart
from claude_sessions.models import Source, source_of
from support import old_chats
from support.fakes import FakeApprover, RecordingHub
from support.named import OWNER, TimedSession, setup_entry, write_setups
from support.switch_runtime import CheckedStore
from support.switching import TARGET, SwitchAdapter

ACTIONS = (
    ("open", 3), ("send", 8), ("burst", 6), ("stop_and_send", 2), ("stop", 3),
    ("interrupt", 2), ("die", 2),
    ("edit", 4), ("damage", 1), ("delete_setup", 1), ("restart", 2), ("reload", 2),
    ("switch", 2), ("new_chat", 3), ("remove", 1), ("crash", 1), ("report", 4), ("late_wait", 3),
)  # fmt: skip
PAUSES_S = (0, 0, 0.01, 1, 30)
SETUP_IDS = ("0a1b2c3d", "11111111")


class CheckingAdapter(SwitchAdapter):
    """Checks the rules at the moment a process is started."""

    def __init__(self, sequence: "NamedSequence", source: Source) -> None:
        super().__init__()
        self.sequence, self.source = sequence, source

    def open(self, spec, decide, ask, log_call=None) -> TimedSession:
        self.sequence.check_start(spec, self.source)
        session = TimedSession(spec, self.reply)
        session.rng = self.sequence.rng
        session.chat = self.sequence.chats[spec.agent_id]
        self.sequence.processes.append(session)
        return session


class NamedSequence:
    """One seed run to its end; `violations` holds every rule it broke."""

    def __init__(self, seed: int, folder: Path, setups_file: Path) -> None:
        self.rng = random.Random(seed)
        self.folder, self.file = folder, setups_file
        self.repo = folder / "Demo"
        self.repo.mkdir(parents=True)
        (folder / "hub-token").write_text("t", encoding="ascii")
        # The settings as the owner last wrote them; None while the file is damaged.
        self.setups: dict[str, str] | None = {}
        self.kept: dict[str, str] = {}
        self.processes: list[TimedSession] = []
        self.asked: dict[str, set[Source]] = {}  # Agent -> the sources the owner chose for it.
        self.sent: dict[str, str | None] = {}  # Accepted message -> its turn id.
        self.excused: set[str] = set()  # A stop or crash came before they were delivered.
        self.dropped: set[str] = set()
        self.removed: set[str] = set()
        self.violations: list[str] = []
        self.met: Counter[str] = Counter()
        self.chats: Counter[str] = Counter()  # Agent -> how many new chats it had.
        self.tasks: set[asyncio.Task] = set()
        self.count = 0
        # Half the seeds never ask for another source, so any move there is a bug.
        self.may_move = seed % 2 == 0
        self.manager: SessionManager | None = None

    async def go(self) -> None:
        self.start_daemon()
        self.write(dict.fromkeys(SETUP_IDS, "first words"))
        await self._open(f"M{SETUP_IDS[0]}")
        names, weights = zip(*ACTIONS, strict=True)
        for _ in range(self.rng.randrange(10, 40)):
            await self.act(self.rng.choices(names, weights)[0])
            for _ in range(self.rng.choice((0, 0, 1, 2, 5))):
                await asyncio.sleep(0)
            await asyncio.sleep(self.rng.choice(PAUSES_S))
            self.check()
        await asyncio.sleep(3 * 3600)
        if stuck := [task for task in self.tasks if not task.done()]:
            self.violations.append(f"never came back: {stuck}")
        self.check()
        self.check_messages()
        await self.manager.stop_all()

    def start_daemon(self) -> None:
        bus = EventBus()
        bus.add_observer(self._observe)
        bus.add_observer(lambda event: old_chats.on_event(self, event))
        checks = SimpleNamespace(
            world=SimpleNamespace(violations=self.violations), check_file=lambda: None
        )
        adapters = {
            source: CheckingAdapter(self, source) for source in (Source.CLAUDE, Source.LOCAL)
        }
        hub_token = self.folder / "hub-token"
        loop = asyncio.get_running_loop()
        self.store = CheckedStore(self.folder / "agents.json", checks)
        deps = ManagerDeps(
            store=self.store,
            adapter=RoutingAdapter(adapters),
            approver=FakeApprover(),
            notifier=Notifier("127.0.0.1", 1, hub_token, send=RecordingHub()),
            find_transcript_cwd={}.get,
            clock=lambda: 1_800_000_000 + loop.time(),
            repo_roots=(self.folder,),
            bus=bus,
        )
        self.manager = SessionManager(deps)
        self.manager.load()

    def _observe(self, event: dict[str, Any]) -> None:
        if event["type"] == "dropped":
            self.dropped.update(event["turn_ids"])

    # The settings file

    def write(self, setups: dict[str, str]) -> None:
        self.setups = self.kept = setups
        entries = (
            setup_entry(f"M{setup_id}", setup_id, repo=str(self.repo), instructions=words)
            for setup_id, words in setups.items()
        )
        write_setups(self.file, *entries)

    # The checks

    def check_start(self, spec, source: Source) -> None:
        """At most one process per agent, with the words the file has right now."""
        agent = spec.agent_id
        session = self.manager.session(agent)
        # A switch that was called off goes back with the words it read before; its line stays.
        is_going_back = session.switch_note is not None and spec.resume is not None
        if any(one.spec.agent_id == agent and not one.is_gone for one in self.processes):
            self.violations.append(f"a second process for {agent}")
        if source not in self.asked.get(agent, set()):
            self.violations.append(f"{agent} moved to {source} by itself")
        if self.setups is None:
            if not is_going_back:
                self.violations.append("started while the settings can't be read")
        elif spec.instructions != self.setups.get(session.record.named):
            self.violations.append(f"started with {spec.instructions!r}")

    def check(self) -> None:
        ids = Counter(session.record.named for session in self.manager.all_sessions())
        self.violations += [
            f"{count} agents for {key}" for key, count in ids.items() if key and count > 1
        ]
        self.violations += [
            f"process of {one.spec.agent_id} without its agent"
            for one in self.processes
            if not one.is_gone and one.spec.agent_id not in self.manager.by_id()
        ]

    def check_messages(self) -> None:
        got = Counter(prompt for process in self.processes for prompt in process.prompts)
        for text, turn_id in self.sent.items():
            is_lost = got[text] == 0 and text not in self.excused and turn_id not in self.dropped
            if is_lost or got[text] > 1:
                self.violations.append(f"{text} arrived {got[text]} times")
        self.violations += old_chats.misdelivered(self)
        self.met["delivered"] += sum(got[text] == 1 for text in self.sent)

    def excuse(self) -> None:
        """Something is about to end processes: what isn't delivered yet may be lost with them."""
        got = {prompt for process in self.processes for prompt in process.prompts}
        self.excused |= {text for text in self.sent if text not in got}

    # The actions

    def spawn(self, work) -> None:
        self.tasks.add(asyncio.create_task(self._try(work)))

    async def _try(self, work) -> Any:
        """Run one call; a refusal is fine, anything else is a bug."""
        try:
            return await work
        except SessionError:
            self.met["refused"] += 1
            return None
        except Exception as error:
            self.violations.append(repr(error))
            raise

    async def _open(self, name: str) -> None:
        agent = open_named(self.manager, name, None)["agent"]
        self.asked.setdefault(agent, {Source.CLAUDE})

    async def _send(self, agent: str, interrupt: bool) -> None:
        self.count += 1
        text = f"{OWNER}message {self.count}"
        self.sent[text] = None
        try:
            self.sent[text] = (await self.manager.send(agent, text, interrupt)).get("turn_id")
        except SessionError as error:
            del self.sent[text]  # Refused, so never accepted.
            # A Stop in the middle of a reload may be told so: the sender is asked to resume it.
            if "already running" in str(error) and not str(error).startswith("Reloading"):
                self.violations.append(f"{text} met another send: {error}")
            if OLD_CHAT_WORDS in str(error):  # Those are for what Signal itself sends.
                self.violations.append(f"{text} was taken for an old chat's")
            raise

    async def _switch(self, name: str, agent: str, new_chat: bool) -> None:
        here = source_of(self.manager.session(agent).record.model)
        target = TARGET if self.may_move and here is Source.CLAUDE else "sonnet"
        self.asked[agent].add(source_of(target))
        if new_chat:
            self.excuse()
        await switch_named(self.manager, name, target, new_chat)
        self.chats[agent] += new_chat
        self.met["new_chat" if new_chat else "switched"] += 1

    async def _restart(self, agent: str) -> None:
        self.excuse()
        await restart.handle(SimpleNamespace(manager=self.manager), {"id": agent})

    async def act(self, action: str) -> None:
        setup_id = self.rng.choice(SETUP_IDS)
        name = f"M{setup_id}"
        if action == "open":
            return self.spawn(self._open(name))
        if action == "damage":
            self.setups = None
            self.file.write_text("{", encoding="utf-8")
            return None
        if action == "edit":
            self.count += 1
            return self.write(
                {**dict.fromkeys(SETUP_IDS, "same"), **self.kept, setup_id: f"words {self.count}"}
            )
        if action == "delete_setup":
            return self.write({key: words for key, words in self.kept.items() if key != setup_id})
        if action == "crash":
            return await self.crash()
        if action == "reload":
            self.excuse()
            return self.spawn(reload.reload_agents(self.manager, poll_s=5))
        found = [s for s in self.manager.all_sessions() if s.record.named == setup_id]
        if found:
            self._act_on(action, name, found[0])

    def _act_on(self, action: str, name: str, session) -> None:
        manager, agent = self.manager, session.record.id
        if action in ("send", "stop_and_send"):
            self.spawn(self._send(agent, action == "stop_and_send"))
        elif action == "burst":  # At once, often just after the owner changed its words.
            if self.setups is not None and self.rng.random() < 0.5:
                self.count += 1
                self.write(self.setups | {session.record.named: f"words {self.count}"})
            for _ in range(3):
                self.spawn(self._send(agent, False))
        elif action in ("switch", "new_chat"):
            self.spawn(self._switch(name, agent, action == "new_chat"))
        elif action == "report":
            old_chats.leave_report(self, session)
        elif action == "late_wait":
            old_chats.end_wait(self, session)
        elif action == "interrupt":
            self.spawn(manager.interrupt(agent))
        elif action == "restart":
            self.spawn(self._restart(agent))
        elif action == "stop":
            self.excuse()
            self.spawn(manager.stop(agent))
        elif action == "remove" and agent not in self.removed:
            self.removed.add(agent)
            self.excuse()
            self.spawn(manager.remove(agent))
        elif action == "die" and session.agent is not None:
            self.excuse()
            live = [one for one in self.processes if one.spec.agent_id == agent and not one.is_gone]
            for process in live:
                process.die()

    async def crash(self) -> None:
        """The daemon dies mid-everything and a new one loads the file."""
        self.excuse()
        self.store.is_dead = True
        others = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
        for task in others:
            task.cancel()
        if others:
            await asyncio.wait(others)
        for process in self.processes:
            process.is_gone = True
        for module_state in (switch._tasks, reload._deferred, reload._pending, self.tasks):
            module_state.clear()
        self.start_daemon()
