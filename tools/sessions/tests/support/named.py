"""The owner's named managers for the tests: their settings file, and a daemon to open them on.

NamedRig's agents save a transcript with their first reply, as Claude does, so a conversation
is resumed only once there is one.
"""

import asyncio
import json
import os
import random
from pathlib import Path
from typing import Any

from claude_sessions.agents import AgentEvent, AssistantText, TurnEnded
from support.switching import SwitchSession, two_sources

NAME, SETUP_ID = "Desk", "0a1b2c3d"
OWNER = "[Signal console] Alex: "  # How the console starts what the owner types.
DELAYS_S = (0, 0.01, 1, 20)  # TimedSession's, on a virtual clock.


def setup_entry(name: str = NAME, setup_id: str = SETUP_ID, **values: Any) -> dict[str, Any]:
    """One manager as the console writes it."""
    entry = {"id": setup_id, "name": name, "model": None, "repo": None, "instructions": ""}
    return entry | values


def write_setups(file: Path, *entries: dict[str, Any]) -> None:
    """Replace the settings file, whole."""
    file.write_text(json.dumps({"version": 1, "managers": list(entries)}), encoding="utf-8")


def transcript(session_id: str) -> Path:
    """Where NamedRig's agents save this conversation."""
    return Path(os.environ["CLAUDE_CONFIG_DIR"]) / "projects" / "demo" / f"{session_id}.jsonl"


def saving_reply(prompt: str, session_id: str) -> list[AgentEvent]:
    """Save the conversation, then answer."""
    file = transcript(session_id)
    file.parent.mkdir(parents=True, exist_ok=True)
    file.touch()
    return [AssistantText("ok"), TurnEnded(session_id, "ok", False, None, 0.5)]


class TimedSession(SwitchSession):
    """A process whose turns take a while, and that closes slowly now and then."""

    rng: random.Random
    due: asyncio.TimerHandle | None = None

    async def send(self, prompt: str) -> None:
        self.prompts.append(prompt)
        loop = asyncio.get_running_loop()
        answer = saving_reply(prompt, self.session_id)
        self.due = loop.call_later(self.rng.choice(DELAYS_S), lambda: self.emit(*answer))

    async def interrupt(self) -> None:
        if self.due is not None:
            self.due.cancel()
        await super().interrupt()

    async def close(self) -> None:
        await asyncio.sleep(self.rng.choice(DELAYS_S))
        await super().close()


class NamedRig:
    """A daemon over a fake Claude and a fake local agent, with one named manager set up."""

    def __init__(self, daemon: Any, repo: Path, setups_file: Path) -> None:
        self.daemon, self.repo, self.file = daemon, repo, setups_file
        self.router, self.claude, self.local = two_sources()
        self.claude.reply = self.local.reply = saving_reply
        self.agent = ""

    async def start(self) -> None:
        self.daemon.adapter = self.router
        await self.daemon.crash_and_restart()
        self.set_up()

    def set_up(self, **values: Any) -> None:
        """Write the one setup, with these values changed."""
        write_setups(self.file, setup_entry(**({"repo": str(self.repo)} | values)))

    def damage(self) -> None:
        self.file.write_text('{"version": 1, "managers": [', encoding="utf-8")

    async def open(self) -> dict[str, Any]:
        opened = await self.daemon.call("open_named", name=NAME)
        self.agent = opened["agent"]
        return opened

    async def send(self, prompt: str, **args: Any) -> dict[str, Any]:
        return await self.daemon.call("send", id=self.agent, prompt=prompt, **args)

    async def talk(self, prompt: str) -> None:
        """Send it and wait for the reply."""
        await self.send(prompt)
        await self.daemon.wait_for_state(self.agent, "idle")

    async def switch(self, model: str, **args: Any) -> dict[str, Any]:
        return await self.daemon.call("switch_named", name=NAME, model=model, **args)

    @property
    def session(self) -> Any:
        return self.daemon.manager.session(self.agent)

    @property
    def record(self) -> Any:
        return self.session.record

    @property
    def processes(self) -> list[Any]:
        """Every process started, oldest first within its source."""
        return [*self.claude.sessions, *self.local.sessions]

    @property
    def prompts(self) -> list[str]:
        return [prompt for process in self.processes for prompt in process.prompts]
