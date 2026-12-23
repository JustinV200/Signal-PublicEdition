"""Codex agents through a real ManagedSession: a Stop while starting, usage and cost."""

import json
import sys
from pathlib import Path

import pytest
from support.codex_harness import do, fake_deps, only_new_processes
from support.fakes import FakeAdapter

from claude_sessions.agents import RoutingAdapter
from claude_sessions.agents.codex import CodexAdapter
from claude_sessions.daemon.usage_report import UsageReporter
from claude_sessions.models import Source, codex_limits

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(sys.platform == "win32", reason="Codex runs on Linux only"),
]
MODEL = "codex/gpt-6.2-sol"


@pytest.fixture
def log(tmp_path: Path, monkeypatch, model_settings) -> Path:
    only_new_processes(monkeypatch)
    codex_limits.forget()
    model_settings.write_text(
        json.dumps({"version": 1, "sources": {"claude": True, "codex": True}}), encoding="utf-8"
    )
    return tmp_path / "fake.log"


async def with_codex(daemon, tmp_path: Path, log: Path, **settings) -> None:
    codex = CodexAdapter(tmp_path / "codex-state", fake_deps(log, **settings))
    daemon.adapter = RoutingAdapter({Source.CLAUDE: FakeAdapter(), Source.CODEX: codex})
    await daemon.crash_and_restart()


def received(log: Path, method: str) -> list[dict]:
    if not log.exists():
        return []
    lines = log.read_text(encoding="utf-8").splitlines()
    return [m.get("params", {}) for m in map(json.loads, lines) if m.get("method") == method]


def prompts(log: Path) -> list[str]:
    return [params["input"][0]["text"] for params in received(log, "turn/start")]


@pytest.mark.parametrize("is_stop_and_send", [False, True])
@pytest.mark.parametrize(
    "phase",
    ["initialize", "account/read", "model/list", "thread/start", "thread/resume", "turn/started"],
)
async def test_a_stop_during_the_start_is_kept(
    tmp_path: Path, repo: Path, daemon, log: Path, phase: str, is_stop_and_send: bool
):
    await with_codex(daemon, tmp_path, log)
    args = {"repo": str(repo), "model": MODEL}
    if phase == "thread/resume":
        first = await daemon.call("create_manager", prompt="hello", **args)
        await daemon.wait_for_state(first["id"], "idle")
        await daemon.call("stop", id=first["id"])
    await with_codex(daemon, tmp_path, log, wait=[phase])
    before = prompts(log)
    seen = len(received(log, "turn/start" if phase == "turn/started" else phase))

    if phase == "thread/resume":
        agent_id = (await daemon.call("resume", session=first["id"], prompt="OLD"))["id"]
    else:
        agent_id = (await daemon.call("create_manager", prompt="OLD", **args))["id"]
    method = "turn/start" if phase == "turn/started" else phase
    await daemon.until(lambda: len(received(log, method)) > seen)

    session = daemon.manager.session(agent_id)
    if is_stop_and_send:
        await session.send("NEW", interrupt=True)
    else:
        await session.interrupt()
    Path(f"{log}.go").touch()

    status = await daemon.wait_for_state(agent_id, "idle")
    await daemon.until(lambda: session.queued_count == 0 and session.turn_id is None)
    assert status["error"] is None
    sent = prompts(log)[len(before) :]
    # Held at turn/started, the old turn was already written; it is interrupted.
    old = ["OLD"] if phase == "turn/started" else []
    assert sent == old + (["NEW"] if is_stop_and_send else [])
    assert len(received(log, "turn/interrupt")) == len(old)


class Recorded(UsageReporter):
    def __init__(self) -> None:
        self.windows: list = []
        self.costs: list = []

    def report_windows(self, windows) -> None:
        self.windows.append(windows)

    def add_cost(self, usd: float) -> None:
        self.costs.append(usd)

    async def close(self) -> None:
        pass


async def test_codex_usage_not_sent_as_claude_and_no_cost(
    tmp_path: Path, repo: Path, daemon, log: Path
):
    await with_codex(daemon, tmp_path, log)
    reporter = Recorded()
    window = {"usedPercent": 42, "windowDurationMins": 300, "resetsAt": 4_000_000_000}
    prompt = do({"usage": {"primary": window}}, {"say": "ok"})
    created = await daemon.call("create_manager", repo=str(repo), prompt="hello", model=MODEL)
    await daemon.wait_for_state(created["id"], "idle")
    session = daemon.manager.session(created["id"])
    object.__setattr__(session._deps, "usage_reporter", reporter)

    await daemon.call("send", id=created["id"], prompt=prompt)
    await daemon.until(lambda: codex_limits.limits())
    await daemon.wait_for_state(created["id"], "idle")

    assert (reporter.windows, reporter.costs) == ([], [])
    assert session.record.cost_usd == 0
    assert codex_limits.limits() == [
        {"window": "five_hour", "used": 0.42, "resets_at": 4_000_000_000}
    ]
