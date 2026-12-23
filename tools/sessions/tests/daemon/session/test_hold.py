"""The hold of a switch of models, from outside it: what an ordinary launch still does, and
the two paths that make a record and must ask about a hold last.
"""

from pathlib import Path

import pytest
from support.live_claude import UNUSED_INBOX, LiveEntry
from support.transcripts import write_transcript

from claude_sessions.daemon import adopt_table
from claude_sessions.daemon.session import SWITCHING_WORDS, Hold
from claude_sessions.ipc import DaemonRequestError

pytestmark = pytest.mark.asyncio


async def test_launch_without_hold_unchanged(fake_adapter_daemon, repo: Path, monkeypatch) -> None:
    daemon = fake_adapter_daemon
    given = []
    real_open = daemon.adapter.open

    def spy(spec, decide, ask, log_call=None):
        given.append((spec, decide, ask))
        return real_open(spec, decide, ask, log_call)

    monkeypatch.setattr(daemon.adapter, "open", spy)
    made = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.wait_for_state(made["id"], "idle")
    session = daemon.manager.session(made["id"])
    session.record.cli_total_usd = 3.0
    await daemon.call("stop", id=made["id"])
    daemon.adapter.reply = lambda prompt, session_id: []
    await daemon.call("resume", session=made["id"], prompt="go on")
    await daemon.until(lambda: daemon.adapter.sessions[-1].prompts)

    spec, decide, ask = given[-1]
    # The gate's own callbacks, not wrapped to count an answer.
    assert (decide, ask) == (session._gate.decide, session._gate.ask)
    assert spec.resume == made["claude_session_id"]
    assert daemon.adapter.sessions[-1].prompts == ["go on"]
    assert session.record.cli_total_usd == 3.0  # A resumed conversation keeps its count.
    assert (session.hold, session.switch_note) == (None, None)


def _hold(session) -> None:
    session.hold = Hold(to_label="warm, local", from_label="Claude's default")


async def test_resume_refused_before_admit(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    made = await daemon.call("create_manager", repo=str(repo), prompt="work")
    await daemon.wait_for_state(made["id"], "idle")
    await daemon.call("stop", id=made["id"])
    session = daemon.manager.session(made["id"])
    opened = len(daemon.adapter.sessions)

    # A switch begins while resume is still looking: the last check before admit sees it.
    async def hold_meanwhile(record) -> None:
        _hold(session)

    with monkeypatch.context() as patch:
        patch.setattr(daemon.manager, "refuse_if_open_elsewhere", hold_meanwhile)
        with pytest.raises(DaemonRequestError, match=SWITCHING_WORDS):
            await daemon.call("resume", session=made["id"], prompt="go on")
    session.hold = None

    assert len(daemon.adapter.sessions) == opened and session.record.state.value == "stopped"


async def test_adopt_refused_before_admit(
    fake_adapter_daemon, repo: Path, short_tmp: Path, monkeypatch
) -> None:
    daemon = fake_adapter_daemon
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(short_tmp))
    entry = LiveEntry(short_tmp / "sessions", repo, UNUSED_INBOX).write()
    write_transcript(short_tmp, repo, entry.session_id, "earlier work")
    agent = await daemon.call("adopt", pid=entry.pid)
    await daemon.call("stop", id=agent["id"])
    session = daemon.manager.session(agent["id"])
    real_find = adopt_table.find_readoptable

    # A switch begins while adopt is still looking at the earlier record.
    def find_and_hold(sessions, conversation):
        _hold(session)
        return real_find(sessions, conversation)

    monkeypatch.setattr(adopt_table, "find_readoptable", find_and_hold)
    with pytest.raises(DaemonRequestError, match=SWITCHING_WORDS):
        await daemon.call("adopt", pid=entry.pid)

    session.hold = None
    assert daemon.manager.session(agent["id"]) is session  # Never replaced.
    assert session.record.state.value == "stopped"
