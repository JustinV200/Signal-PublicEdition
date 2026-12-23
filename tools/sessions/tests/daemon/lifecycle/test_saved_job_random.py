"""Whatever happens to a manager in throttled mode, its first message is delivered once, or is
still saved, or the owner stopped the manager, or it is marked in doubt with its text shown."""

import asyncio
import contextlib
import random
from pathlib import Path

import pytest
from support.fleet import Fleet

from claude_sessions.daemon import SessionError
from claude_sessions.daemon.lifecycle import restart_agent
from claude_sessions.daemon.session import agent_node
from claude_sessions.ipc.ops import AgentRequest

pytestmark = pytest.mark.asyncio

# Loop turns after which every reaction to one action has happened (fakes only, no real waits).
SETTLE_TURNS = 30
MAX_AGENTS = 6
ACTIONS = {
    "start": 3,
    "message": 3,
    "ready": 4,
    "sent": 4,
    "end": 6,
    "stop": 0.5,
    "mode": 2,
    "die": 1.5,
    "restart": 3,
    "crash": 0.7,
    "shutdown": 0.7,
}


@pytest.fixture
def fleet(fake_adapter_daemon, repo: Path) -> Fleet:
    return Fleet(fake_adapter_daemon, repo)


class RandomFleet:
    """Random starts (slow, failed), messages, sends that hang or fail, turn ends, program
    deaths, stops, restarts of one manager and of the daemon."""

    def __init__(self, fleet: Fleet, seed: int) -> None:
        self.fleet, self.rng = fleet, random.Random(seed)
        self.first: dict[str, str] = {}  # Agent id -> what it must get.
        self.stopped: set[str] = set()
        self.answered_doubt: set[str] = set()  # The owner went on in the same conversation.
        self.at_once: set[str] = set()  # Never waited, so nothing was saved: as without the mode.
        self.slow, self.sending = [], []
        self.is_calm = False  # Nothing goes wrong any more.
        self.said = 0
        self.messages: list[asyncio.Task[None]] = []  # Kept, or asyncio drops them.
        fleet.daemon.adapter.on_open = self._set_up

    def _set_up(self, agent) -> None:
        if self.is_calm:
            return
        if self.rng.random() < 0.5:
            agent.may_start.clear()
            self.slow.append(agent)
        if self.rng.random() < 0.3:
            agent.may_send.clear()
            self.sending.append(agent)
        if self.rng.random() < 0.15:
            agent.start_error = RuntimeError("no such program")
        if self.rng.random() < 0.1:
            agent.send_error = OSError("the pipe broke")

    @property
    def manager(self):
        return self.fleet.daemon.manager

    def session(self, agent_id: str):
        return self.manager.session(agent_id)

    def pick(self, is_wanted) -> str | None:
        """A random manager the owner didn't stop, for whose session is_wanted holds."""
        found = [i for i in self.first if i not in self.stopped and is_wanted(self.session(i))]
        return self.rng.choice(found) if found else None

    async def step(self) -> None:
        action = self.rng.choices(list(ACTIONS), list(ACTIONS.values()))[0]
        await getattr(self, f"_{action}")()

    async def _start(self) -> None:
        if len([i for i in self.first if self.session(i).is_live]) < MAX_AGENTS:
            text = f"job {len(self.first)}"
            request = AgentRequest(repo=str(self.fleet.repo), prompt=text)
            agent_id = (await self.manager.create_manager(request))["id"]
            self.first[agent_id] = text
            if not self.session(agent_id).record.first_prompts:
                self.at_once.add(agent_id)

    async def _message(self) -> None:
        agent_id = self.pick(lambda s: s.is_live or s.record.first_prompts)
        if agent_id is not None:
            await self.message(agent_id)

    async def message(self, agent_id: str) -> None:
        """The owner writes to it; in doubt, that answers the text the owner was shown."""
        await self.session(agent_id).wait_closed()
        self.said += 1
        text, is_live = f"more {self.said}", self.session(agent_id).is_live
        if self.session(agent_id).record.is_sending_first:
            if is_live:
                self.answered_doubt.add(agent_id)
            else:  # A new conversation, with this as its first message.
                self.first[agent_id] = text
                self.answered_doubt.discard(agent_id)
                self.at_once.discard(agent_id)
        sending = asyncio.create_task(self._send(agent_id, text))
        self.messages.append(sending)
        if not is_live:  # Asks for the transcript in a thread; a live agent's send may hang.
            await sending

    async def _send(self, agent_id: str, text: str) -> None:
        with contextlib.suppress(SessionError):  # The send itself may fail.
            await self.manager.send(agent_id, text)

    async def _ready(self) -> None:
        if self.slow:
            self.slow.pop(self.rng.randrange(len(self.slow))).may_start.set()

    async def _sent(self) -> None:
        if self.sending:
            self.sending.pop(self.rng.randrange(len(self.sending))).may_send.set()

    async def _end(self) -> None:
        agent_id = self.pick(
            lambda s: s.record.state == "working" and s.agent.prompts and s.agent.may_send.is_set()
        )
        if agent_id is not None:
            self.fleet.end_turn(agent_id)

    async def _stop(self) -> None:
        agent_id = self.pick(lambda s: True)
        if agent_id is not None:
            self.stopped.add(agent_id)
            await self.manager.stop(agent_id)

    async def _mode(self) -> None:
        self.manager.throttled_mode.set(self.rng.random() < 0.8, self.rng.randrange(1, 4))

    async def _die(self) -> None:
        agent_id = self.pick(lambda s: s.agent is not None)
        if agent_id is not None:
            self.session(agent_id).agent.die()

    async def _restart(self) -> None:
        agent_id = self.pick(lambda s: not s.is_live and s.record.first_prompts)
        if agent_id is None:
            return
        record = self.session(agent_id).record
        if record.is_sending_first:
            with pytest.raises(SessionError, match=record.first_prompts[0]):
                await restart_agent(self.manager, agent_id)
        else:
            await restart_agent(self.manager, agent_id)

    async def _crash(self) -> None:
        self.slow, self.sending = [], []
        await self.fleet.daemon.crash_and_restart()

    async def _shutdown(self) -> None:
        self.slow, self.sending = [], []
        await self.fleet.daemon.close()
        await self.fleet.daemon.start()

    async def check(self) -> None:
        for _ in range(SETTLE_TURNS):
            await asyncio.sleep(0)
        for agent_id, text in self.first.items():
            self._check_one(agent_id, text)
        view = self.fleet.mode.view()
        states = [self.session(agent_id).record.state for agent_id in self.first]
        assert view["working"] == states.count("working"), "no place lost or taken twice"
        assert not (view["waiting"] and view["on"] and view["working"] < view["agents"])

    def _check_one(self, agent_id: str, text: str) -> None:
        record, delivered = self.session(agent_id).record, self.fleet.delivered(agent_id)
        assert len(set(delivered)) == len(delivered), "nothing goes out twice"
        if agent_id in self.stopped:
            assert not record.first_prompts
            return
        if agent_id in self.answered_doubt | self.at_once:
            return
        is_saved = record.first_prompts[:1] == [text]
        assert text in delivered or is_saved, "never lost"
        if is_saved and not record.is_sending_first:
            assert text not in delivered, "it would go out again"
        if is_saved and record.is_sending_first and record.state == "error":
            assert text in agent_node(self.session(agent_id))["error"]

    async def drain(self) -> None:
        """Everything works again and the owner answers every row that waits for the owner."""
        self.is_calm = True
        await self._shutdown()
        await self.check()
        for agent_id in self.first:
            if self.session(agent_id).record.is_sending_first:
                await self.message(agent_id)
        await self.check()
        while (agent_id := self.pick(lambda s: s.record.state == "working")) is not None:
            self.fleet.end_turn(agent_id)
            await self.check()


@pytest.mark.parametrize("seed", range(40))
async def test_no_first_message_is_lost_or_sent_twice(fleet: Fleet, seed: int) -> None:
    fleet.mode.set(True, 1)
    run = RandomFleet(fleet, seed)
    for _ in range(80):
        await run.step()
        await run.check()
    await run.drain()
    for agent_id in run.first:
        assert not run.session(agent_id).record.first_prompts, f"seed {seed}: nobody is stuck"
