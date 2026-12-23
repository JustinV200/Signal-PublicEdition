"""Room runs: what the randomized rule test doesn't pin down, each as one plain story."""

import asyncio
import dataclasses
from pathlib import Path

import pytest
import pytest_asyncio
from support.runs import ROOMS, RunWorld, run_id, spec

from claude_sessions.daemon.rooms.run_spec import MAX_PAUSED_S
from claude_sessions.daemon.rooms.store import run_store
from claude_sessions.daemon.rooms.usage import UNAVAILABLE_WORDS, refuse_when_paused
from claude_sessions.daemon.session import SessionError
from claude_sessions.ipc.ops import AgentRequest


@pytest_asyncio.fixture
async def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    state = tmp_path / "state"
    monkeypatch.setenv("SESSIONS_STATE_DIR", str(state))
    state.mkdir()
    made = RunWorld(state)
    yield made
    await made.manager.stop_all()


@pytest.mark.asyncio
async def test_start_never_waits_and_a_stop_wins(world: RunWorld) -> None:
    world.check.is_held = True
    run = run_id(1)
    assert world.runs.start(spec(run))["state"] == "working"
    await world.settle()

    assert (await world.runs.stop(ROOMS[0], run))["state"] == "stopped"
    world.check.release()
    await world.settle()

    assert world.adapter.sessions == [] and world.state(run) == "stopped"
    assert world.runs.start(spec(run))["state"] == "stopped"
    # An id never started is stopped too, and another room learns nothing of either.
    assert (await world.runs.stop(ROOMS[0], run_id(2)))["state"] == "stopped"
    assert world.state(run, ROOMS[1]) == "unknown"


@pytest.mark.asyncio
async def test_a_finished_answer_is_cut_and_survives_a_restart(world: RunWorld) -> None:
    run = run_id(1)
    world.runs.start(spec(run, "request"))
    await world.settle()
    folder = world.state_dir / "room_requests" / run
    assert folder.is_dir()

    world.session(run).finish("é" * 100_000)
    await world.settle()
    done = world.runs.result(ROOMS[0], run)
    await world.restart()

    assert done["state"] == "done" and done["text"].endswith("it was too long.]")
    assert len(done["text"].encode()) <= 100_000
    assert world.runs.result(ROOMS[0], run) == done
    assert await world.runs.stop(ROOMS[0], run) == done
    assert not folder.exists() and world.alive() == []
    # A request stays in the tree; a room agent's record doesn't.
    assert [s.record.id for s in world.manager.all_sessions()] == [run]


@pytest.mark.asyncio
async def test_a_restart_fails_what_was_working_and_drops_its_leftovers(world: RunWorld) -> None:
    for number, lane in enumerate(("own", "request")):
        world.runs.start(spec(run_id(number), lane))
    await world.settle()
    await world.restart()

    for number in (0, 1):
        result = world.runs.result(ROOMS[0], run_id(number))
        assert (result["state"], result["error"]) == ("failed", "interrupted")
    assert [s.record.id for s in world.manager.all_sessions()] == [run_id(1)]
    assert list((world.state_dir / "room_requests").iterdir()) == []


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("reply", "words"),
    [
        (b'{"verdict": "pause", "code": "over_limit", "reason": "too much used"}', "too much used"),
        (b"not json", UNAVAILABLE_WORDS),  # The tool can't be asked: no words about force=true.
    ],
)
async def test_usage_pause_frees_the_id_and_main_gets_no_prompt(
    world: RunWorld, monkeypatch: pytest.MonkeyPatch, reply: bytes, words: str
) -> None:
    async def pause(args: list[str], stdin: bytes, timeout_s: float) -> bytes:
        return reply

    monkeypatch.setattr("claude_sessions.daemon.usage_guard.check.run_usage_command", pause)
    world.runs._check = refuse_when_paused  # The real check.
    await world.manager.ensure_main(AgentRequest(str(world.state_dir), "hello"))
    await world.settle()
    run = run_id(1)

    world.runs.start(spec(run))
    await world.settle()

    paused = world.runs.result(ROOMS[0], run)
    assert (paused["state"], paused["error"]) == ("paused", f"Usage guard: {words}")
    main = world.manager.all_sessions()
    assert len(main) == 1 and world.session(main[0].record.id).prompts == ["hello"]
    world.runs._check = world.check
    assert world.runs.start(spec(run))["state"] == "working"
    await world.settle()
    assert world.alive()[-1] == run


@pytest.mark.asyncio
async def test_one_room_cannot_fill_a_lane(world: RunWorld) -> None:
    rooms = [ROOMS[0]] * 3 + [ROOMS[1], ROOMS[2], ROOMS[2]]
    for number, room in enumerate(rooms):
        world.runs.start(spec(run_id(number), "read_only", room, folder=str(world.state_dir)))
    await world.settle()

    states = [world.state(run_id(number), room) for number, room in enumerate(rooms)]
    assert states == ["working", "working", "full", "working", "working", "full"]
    world.session(run_id(0)).close_failures = 9
    with pytest.raises(SessionError):
        await world.runs.stop(ROOMS[0], run_id(0))
    # Not confirmed dead, so it keeps its place; the sweep tries again.
    world.runs.start(spec(run_id(9), "read_only", ROOMS[0], folder=str(world.state_dir)))
    await world.settle()
    assert world.state(run_id(9)) == "full"
    world.session(run_id(0)).close_failures = 0
    await world.runs.sweep()
    await world.settle()
    assert world.state(run_id(0)) == "stopped" and run_id(0) not in world.alive()


@pytest.mark.asyncio
async def test_asking_pauses_the_timer_up_to_its_cap(world: RunWorld) -> None:
    run = run_id(1)
    world.runs.start(spec(run, max_s=60))
    await world.settle()
    world.session(run).start_asking()
    await world.settle()

    asking = world.runs.result(ROOMS[0], run)
    assert asking["state"] == "asking" and asking["question"]["id"] == world.questions.waiting[run]
    world.now += 60 + MAX_PAUSED_S - 1
    await world.runs.sweep()
    assert world.state(run) == "asking"
    world.now += 2
    await world.runs.sweep()
    await world.settle()

    result = world.runs.result(ROOMS[0], run)
    assert (result["state"], result["error"]) == ("failed", "timed out")
    assert world.alive() == []


@pytest.mark.asyncio
async def test_a_stop_that_cant_be_recorded_is_not_answered(
    world: RunWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    def disk_full(run: str, record: dict) -> None:
        raise OSError("disk full")

    world.check.is_held = True
    reserved, running = run_id(1), run_id(2)
    world.runs.start(spec(reserved))
    await world.settle()
    write = world.runs._store.write
    monkeypatch.setattr(world.runs._store, "write", disk_full)
    with pytest.raises(OSError):
        await world.runs.stop(ROOMS[0], reserved)

    monkeypatch.setattr(world.runs._store, "write", write)
    world.check.is_held = False
    world.runs.start(spec(running))
    await world.settle()
    monkeypatch.setattr(world.runs._store, "write", disk_full)
    for _ in range(2):
        with pytest.raises(SessionError, match="record"):
            await world.runs.stop(ROOMS[0], running)
    monkeypatch.setattr(world.runs._store, "write", write)
    assert (await world.runs.stop(ROOMS[0], running))["state"] == "stopped"


@pytest.mark.asyncio
async def test_a_slow_usage_check_holds_up_only_its_own_run(world: RunWorld) -> None:
    held = asyncio.get_running_loop().create_future()

    async def check(settings, adapter) -> None:
        calls.append(True)
        if len(calls) == 1:  # The first run's check is the slow one.
            await held

    calls: list[bool] = []
    world.runs._check = check
    world.runs.start(spec(run_id(1)))
    world.runs.start(spec(run_id(2), room=ROOMS[1]))
    await world.settle()

    assert world.alive() == [run_id(2)]
    held.set_result(None)


def test_records_keep_ids_used(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unreadable record still holds its id, and pruning never drops a working run."""
    monkeypatch.setattr(run_store, "MAX_RECORDS", 2)
    store = run_store.RunStore(tmp_path)
    store.write(run_id(1), {"room": ROOMS[0], "state": "working", "text": "", "error": None})
    for number in (2, 3, 4):
        store.write(run_id(number), {"room": ROOMS[0], "state": "done", "text": "", "error": None})

    assert run_id(1) in store.ids() and len(store.ids()) == 2
    (tmp_path / "room_runs" / f"{run_id(1)}.json").write_text("{not json", encoding="utf-8")
    broken = store.read(run_id(1))
    assert broken is not None and (broken["state"], broken["room"]) == ("failed", "")


@pytest.mark.asyncio
async def test_usage_checks_cant_pile_up_past_the_lane(world: RunWorld) -> None:
    world.check.is_held = True
    for number in range(1, 8):
        world.runs.start(spec(run_id(number)))
    await world.settle()

    assert len(world.check.waiting) == 4  # The lane's places; no check for the rest.
    assert [world.state(run_id(number)) for number in (5, 6, 7)] == ["full"] * 3
    world.check.release()
    await world.settle()
    assert len(world.alive()) == 4


@pytest.mark.asyncio
async def test_a_room_run_never_starts_an_abliterated_model(
    world: RunWorld, model_settings: Path
) -> None:
    model_settings.write_text('{"version": 1, "sources": {"local": true}}')
    run = run_id(1)

    world.runs.start(dataclasses.replace(spec(run), model="local/example-abliterated"))
    await world.settle()

    assert world.state(run) == "failed" and world.adapter.sessions == []
    assert "isn't pinned" in world.runs.result(ROOMS[0], run)["error"]


@pytest.mark.asyncio
async def test_room_run_on_local_model(world: RunWorld, model_settings) -> None:
    model_settings.write_text('{"version": 1, "sources": {"local": true}}')

    world.runs.start(dataclasses.replace(spec(run_id(1)), model="local/example"))
    await world.settle()

    [session] = world.adapter.sessions
    assert session.run == run_id(1)
    assert world.manager.session(run_id(1)).record.model == "local/example"
