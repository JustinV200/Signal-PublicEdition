"""A private job that throttled mode holds back: kept over restarts, and in its own file only."""

from pathlib import Path

import pytest
from support.fleet import Fleet
from support.private_jobs import CANARY, PROMPT, job_args

from claude_sessions.daemon.background.private_waiting import check

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("how", ["crash", "shutdown", "its program ends"])
async def test_it_comes_back_in_line_and_only_its_own_file_has_its_words(
    fake_adapter_daemon, server, tmp_path: Path, how: str
) -> None:
    daemon, fleet = fake_adapter_daemon, Fleet(fake_adapter_daemon, tmp_path / "Proj")
    args = job_args(tmp_path)
    await fleet.view(on=True, agents=1)
    first = await fleet.start("one")
    job = (await daemon.call("private_start", **args))["id"]
    await fleet.waiting(1)
    assert (await daemon.call("status", id=job))["waits_turn"] is True
    await daemon.call("send", id=job, prompt="and be brief")

    if how == "its program ends":
        fleet.agent(job).die()
        await daemon.wait_for_state(job, "error")
        await daemon.until(lambda: not daemon.manager.session(job).is_live)
        fleet.end_turn(first)
        await daemon.call("restart", id=job)
    else:
        if how == "crash":
            await daemon.crash_and_restart()
        else:
            await daemon.close()
            await daemon.start()
        await check(daemon.manager)
    both = f"{PROMPT}\n\nand be brief"
    await daemon.until(lambda: fleet.delivered(job) == [both])
    assert CANARY in daemon.private_file.read_text(encoding="utf-8")
    assert CANARY not in daemon.records_file.read_text(encoding="utf-8")
    fleet.end_turn(job)
    await daemon.wait_for_state(job, "idle")
    assert daemon.manager.session(job).record.private.first_prompt is None
