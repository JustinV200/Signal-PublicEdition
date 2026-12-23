"""A Stop while an ACP agent is still starting, through a real ManagedSession."""

import asyncio
import json
from pathlib import Path

import pytest
from support.acp_harness import FakeProfile, only_new_processes

from claude_sessions.agents.acp import AcpAdapter
from claude_sessions.agents.adapter import LaunchSpec

pytestmark = pytest.mark.asyncio


class GatedProfile(FakeProfile):
    """Its prepare waits for the gate, when there is one."""

    gate: asyncio.Event | None = None
    is_preparing = False

    async def prepare(self, spec: LaunchSpec):
        self.is_preparing = True
        if self.gate is not None:
            await self.gate.wait()
        return await super().prepare(spec)


@pytest.mark.parametrize("is_stop_and_send", [False, True])
@pytest.mark.parametrize("phase", ["prepare", "initialize", "session/new", "session/resume"])
async def test_a_stop_during_the_start_sends_nothing_of_that_turn(
    tmp_path: Path, repo: Path, monkeypatch, daemon, phase: str, is_stop_and_send: bool
):
    only_new_processes(monkeypatch)
    log = tmp_path / "fake.log"
    profile = GatedProfile(log)
    daemon.adapter = AcpAdapter(profile)
    await daemon.crash_and_restart()  # A fresh manager on that adapter.

    def received(method: str) -> int:
        return log.read_text(encoding="utf-8").count(f'"method": "{method}"') if log.exists() else 0

    def prompts() -> list[str]:
        lines = log.read_text(encoding="utf-8").splitlines()
        sent = [json.loads(line) for line in lines]
        return [
            m["params"]["prompt"][0]["text"] for m in sent if m.get("method") == "session/prompt"
        ]

    async def start_slowly(op: str, **args) -> str:
        """Run op with the phase held; returns the agent's id once the phase is reached."""
        if phase == "prepare":
            profile.gate, profile.is_preparing = asyncio.Event(), False
        else:
            profile.start_as = {"wait": [phase]}
        agent_id = (await daemon.call(op, **args))["id"]
        if phase == "prepare":
            await daemon.until(lambda: profile.is_preparing)
        else:
            await daemon.until(lambda: received(phase))
        return agent_id

    if phase == "session/resume":
        first = await daemon.call("create_manager", repo=str(repo), prompt="hello")
        await daemon.wait_for_state(first["id"], "idle")
        await daemon.call("stop", id=first["id"])
        agent_id = await start_slowly("resume", session=first["id"], prompt="OLD")
    else:
        agent_id = await start_slowly("create_manager", repo=str(repo), prompt="OLD")
    before = prompts() if log.exists() else []

    session = daemon.manager.session(agent_id)
    if is_stop_and_send:
        await session.send("NEW", interrupt=True)
    else:
        await session.interrupt()
    if profile.gate is not None:
        profile.gate.set()
    Path(f"{log}.go").touch()

    status = await daemon.wait_for_state(agent_id, "idle")
    await daemon.until(lambda: session.queued_count == 0 and session.turn_id is None)
    assert status["error"] is None
    assert prompts()[len(before) :] == (["NEW"] if is_stop_and_send else [])
