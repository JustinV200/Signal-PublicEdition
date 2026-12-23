"""The status cache: a saved snapshot answers without a process, and a read never undoes a write."""

import asyncio
import json

from signal_console.setup_snapshot import SNAPSHOT_FILE, StatusCache
from signal_console.setup_snapshot.model import StatusSnapshot


def _rows(*active_ids: str, ids=("vault", "mail", "browser")) -> list[dict]:
    return [{"id": i, "state": "active", "active": i in active_ids or not active_ids} for i in ids]


def _saved(path, rows) -> None:
    snapshot = {"status": rows, "autostart": [], "autostartError": None, "checkedAt": "t0"}
    path.write_text(json.dumps(snapshot), encoding="utf-8")


async def test_saved_snapshot_serves_reads_without_spawning(fake_runner, tmp_path):
    runner = fake_runner(_rows())
    cache = StatusCache(runner)
    _saved(tmp_path / SNAPSHOT_FILE, _rows("mail"))
    cache.attach_file(tmp_path / SNAPSHOT_FILE)

    snapshot = await cache.snapshot()

    assert [r["active"] for r in snapshot.rows] == [False, True, False]
    assert runner.calls == []


async def test_refresh_started_before_a_patch_keeps_the_patched_row(fake_runner, tmp_path):
    runner = fake_runner(_rows())  # the read will say vault is still active
    cache = StatusCache(runner)
    cache.attach_file(tmp_path / SNAPSHOT_FILE)
    await cache.refresh()
    runner.gate, runner.calls = asyncio.Event(), []
    runner.rows = [{**r, "state": "down"} for r in _rows()]

    first = asyncio.create_task(cache.refresh())
    second = asyncio.create_task(cache.refresh(["mail"]))  # queued behind the first
    await asyncio.sleep(0.05)
    cache.patch_active(["vault"], False)
    runner.gate.set()
    await asyncio.gather(first, second)

    rows = {r["id"]: r for r in cache.peek().rows}
    assert rows["vault"]["active"] is False  # the patch beat the read that started before it
    assert rows["mail"]["state"] == "down"  # everything else took the read
    assert runner.peak == 2  # a status plus its autostart at once, never two refreshes at once
    assert json.loads((tmp_path / SNAPSHOT_FILE).read_text())["status"][0]["active"] is False


async def test_invalidate_rereads_only_that_tool_at_low_priority(fake_runner):
    runner = fake_runner(_rows())
    cache = StatusCache(runner)
    await cache.refresh()
    runner.calls.clear()
    runner.rows = [{**r, "state": "down"} for r in runner.rows]

    cache.invalidate(["mail"])
    snapshot = await cache.snapshot()

    status_calls = [
        (args, is_background) for args, is_background in runner.calls if args[0] == "status"
    ]
    assert status_calls and all(
        "--only" in a and a[a.index("--only") + 1] == "mail" for a, _ in status_calls
    )
    assert all(is_background for _, is_background in runner.calls)
    states = {r["id"]: r["state"] for r in snapshot.rows}
    assert states == {"vault": "active", "mail": "down", "browser": "active"}


async def test_empty_cache_reads_once_for_concurrent_readers(fake_runner):
    runner = fake_runner(_rows())
    cache = StatusCache(runner)

    results = await asyncio.gather(cache.snapshot(), cache.snapshot(), cache.snapshot())

    assert all(isinstance(r, StatusSnapshot) for r in results)
    assert sum(1 for args, _ in runner.calls if args[0] == "status") == 1


async def test_one_tool_read_into_an_empty_cache_reads_every_tool(fake_runner):
    runner = fake_runner(_rows())
    cache = StatusCache(runner)

    await cache.refresh(["mail"])

    assert len(cache.peek().rows) == 3
    assert "--only" not in runner.calls[0][0]
