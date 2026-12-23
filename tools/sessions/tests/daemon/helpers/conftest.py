"""A daemon with a fake Claude, a fake local agent, a stand-in local server and the helper
service running."""

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
import pytest_asyncio
from support.fakes import FakeAdapter
from support.local_kinds import LmStudio
from support.openai_server import StandIn

from claude_sessions.agents import RoutingAdapter
from claude_sessions.daemon.background import helpers as helper_service
from claude_sessions.models import Source

LOADED = {"state": "loaded", "loaded_context_length": 32768}


@pytest.fixture
def lm_studio() -> Iterator[StandIn]:
    with StandIn(["warm"], kind=LmStudio({"warm": LOADED})) as server:
        yield server


@pytest.fixture
def settings(model_settings: Path, lm_studio: StandIn):
    """settings(**changes) writes the model settings with Claude and Local on."""

    def write(**changes) -> None:
        base = {
            "version": 1,
            "sources": {"claude": True, "local": True},
            "local": {"base_url": lm_studio.url},
        }
        model_settings.write_text(json.dumps(base | changes))

    write()
    return write


class World:
    def __init__(self, daemon, repo: Path) -> None:
        self.daemon, self.repo = daemon, repo
        self.claude, self.local = FakeAdapter(), FakeAdapter()
        self.service: asyncio.Task | None = None

    async def start(self) -> None:
        self.daemon.adapter = RoutingAdapter({Source.CLAUDE: self.claude, Source.LOCAL: self.local})
        await self.daemon.crash_and_restart()
        self.service = helper_service.start(self.daemon.bus, self.daemon.manager)

    async def manager(self, model: str = "opus") -> str:
        made = await self.daemon.call(
            "create_manager", repo=str(self.repo), prompt="job", model=model
        )
        await self.daemon.wait_for_state(made["id"], "idle")
        return made["id"]

    async def helper(self, parent: str, job: str = "building", **args) -> dict:
        return await self.daemon.call(
            "start_helper", sender=parent, job=job, prompt=f"do {job}", **args
        )

    def session(self, agent_id: str):
        return self.daemon.manager.session(agent_id)

    def heard(self, agent_id: str) -> list[str]:
        """What the agent's processes were sent."""
        claude_id = self.session(agent_id).record.claude_session_id
        opened = [*self.claude.sessions, *self.local.sessions]
        return [p for s in opened if s.session_id == claude_id for p in s.prompts]

    async def reports(self, parent: str, count: int) -> list[str]:
        def found() -> list[str]:
            return [p for p in self.heard(parent) if p.startswith("[Signal helper")]

        await self.daemon.until(lambda: len(found()) >= count)
        return found()


@pytest_asyncio.fixture
async def world(daemon, repo: Path, settings):
    made = World(daemon, repo)
    await made.start()
    yield made
    made.service.cancel()
