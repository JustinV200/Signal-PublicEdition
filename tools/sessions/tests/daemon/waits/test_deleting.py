"""ItemDeleter: an item that can't be deleted is tried ever less often, and logged once."""

import asyncio

import pytest

from claude_sessions.daemon.waits.deleting import MAX_RETRY_S, ItemDeleter
from claude_sessions.daemon.waits.link import SchedulerError
from claude_sessions.daemon.waits.store import Wait

pytestmark = pytest.mark.asyncio

REFRESH_S = 60


async def test_a_failing_delete_backs_off_to_once_an_hour(caplog) -> None:
    now, is_broken, tries = 0.0, True, []

    class Link:
        async def delete_item(self, item_id: str, agent_id: str) -> None:
            tries.append(now)
            if is_broken:
                raise SchedulerError("busy")

    deleter = ItemDeleter(Link(), [Wait("w-1", "s-1", "CI", 0.0, "item-1")], lambda: None)
    deleter._clock = lambda: now

    async def refresh_for(seconds: int) -> None:
        nonlocal now
        for _ in range(seconds // REFRESH_S):
            deleter.retry()
            await asyncio.gather(*deleter._tasks)
            now += REFRESH_S

    await refresh_for(10 * 60 * 60)
    gaps = [later - earlier for earlier, later in zip(tries, tries[1:], strict=False)]
    assert gaps[:3] == [60, 120, 240] and gaps == sorted(gaps) and gaps[-1] == MAX_RETRY_S
    assert [record.message.count("item-1") for record in caplog.records] == [1]

    is_broken = False
    await refresh_for(int(MAX_RETRY_S) + REFRESH_S)
    assert deleter.waits == []
