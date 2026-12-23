"""A session's cost across resumes: what the CLI reports again is never counted twice."""

import json
from pathlib import Path

import pytest

from claude_sessions.agents import TurnEnded

pytestmark = pytest.mark.asyncio


def _reports_total(daemon, total: float) -> None:
    """Sessions opened from now on report this running total at each turn end."""
    daemon.adapter.reply = lambda _prompt, session_id: [
        TurnEnded(session_id, "ok", False, None, total)
    ]


@pytest.fixture
def ledger(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """The costs sent to the usage tool."""
    costs: list[float] = []

    async def record_usage(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        costs.append(json.loads(stdin).get("cost_usd", 0.0))
        return b""

    monkeypatch.setattr(
        "claude_sessions.daemon.usage_report.reporter.run_usage_command", record_usage
    )
    return costs


@pytest.mark.parametrize(
    ("is_old_record", "resumed_total", "next_total", "expected_cost"),
    [
        (False, 0.7, 0.9, 0.9),  # Cumulative, as the CLI reports: only what's new is added.
        (False, 0.2, 0.3, 0.6),  # Lower after a hard kill: it only sets the baseline.
        (False, 0.0, 0.1, 0.6),  # A /clear first: its 0 is the baseline.
        (False, 0.7, 0.1, 0.8),  # A /clear later: the new total counts from zero.
        (True, 0.7, 0.9, 0.7),  # No saved total: the first one only sets the baseline.
    ],
)
async def test_resume_after_a_daemon_restart_counts_only_new_cost(
    fake_adapter_daemon,
    repo: Path,
    ledger: list[float],
    is_old_record: bool,
    resumed_total: float,
    next_total: float,
    expected_cost: float,
) -> None:
    daemon = fake_adapter_daemon
    _reports_total(daemon, 0.5)
    session_id = (await daemon.call("start", repo=str(repo), prompt="hi"))["id"]
    await daemon.wait_for_state(session_id, "idle")
    await daemon.manager.stop_all()
    await daemon.manager.close_usage_reports()
    await daemon.server.close()
    if is_old_record:
        saved = json.loads(daemon.records_file.read_text(encoding="utf-8"))
        del saved["agents"][0]["cli_total_usd"]
        daemon.records_file.write_text(json.dumps(saved), encoding="utf-8")

    await daemon.start()
    totals = iter([resumed_total, next_total])
    daemon.adapter.reply = lambda _prompt, claude_id: [
        TurnEnded(claude_id, "ok", False, None, next(totals))
    ]
    await daemon.call("resume", session=session_id, prompt="again")
    await daemon.wait_for_state(session_id, "idle")
    await daemon.call("send", id=session_id, prompt="more")
    status = await daemon.wait_for_state(session_id, "idle")

    assert status["cost_usd"] == pytest.approx(expected_cost)
    await daemon.manager.close_usage_reports()
    assert sum(ledger) == pytest.approx(expected_cost)


async def test_a_restart_from_a_handoff_counts_the_new_session_from_zero(
    fake_adapter_daemon, repo: Path
) -> None:
    daemon = fake_adapter_daemon
    _reports_total(daemon, 0.5)
    session_id = (await daemon.call("create_manager", repo=str(repo), prompt="work"))["id"]
    await daemon.wait_for_state(session_id, "idle")
    handoff = daemon.state_dir / "handoff.md"
    handoff.write_text("# Handoff\n", encoding="utf-8")
    daemon.manager.session(session_id).record.last_handoff = str(handoff)
    daemon.adapter.sessions[0].die()
    await daemon.wait_for_state(session_id, "error")

    await daemon.call("restart", id=session_id)
    status = await daemon.wait_for_state(session_id, "idle")

    assert daemon.adapter.sessions[1].spec.resume is None
    assert status["cost_usd"] == pytest.approx(1.0)
