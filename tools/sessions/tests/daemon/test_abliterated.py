"""The daemon's side of abliterated models: live switches, the pin op and what agents get."""

import asyncio
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.fake_lms import FakeStudio
from support.fakes import FakeAdapter, FakeAgentSession
from support.local_kinds import LmStudio
from support.openai_server import StandIn

from claude_sessions.agents import RoutingAdapter
from claude_sessions.agents.claude import ClaudeAdapter
from claude_sessions.daemon.fallback.start_again import start_again
from claude_sessions.daemon.helpers import HelperAsk, choose, start_helper
from claude_sessions.daemon.session import SessionError
from claude_sessions.ipc import DaemonRequestError
from claude_sessions.models import Source, load_choices, parse_ref
from claude_sessions.models.abliterated.limits import READING_TOOLS, limits_now
from claude_sessions.models.pins import build_pin, hashing
from claude_sessions.roles import limits_for

pytestmark = pytest.mark.asyncio

NORMAL, HERETIC = "example", "example-heretic"
PIN = {"server": "ollama", "uploader": "u", "format": "gguf", "digest": "d"}


@pytest.fixture
def studio(tmp_path: Path, monkeypatch) -> FakeStudio:
    studio = FakeStudio(tmp_path, monkeypatch)
    studio.add(HERETIC, {"m.gguf": 40})
    return studio


@pytest.fixture
def server(studio: FakeStudio) -> Iterator[StandIn]:
    with StandIn([NORMAL, HERETIC], kind=LmStudio(studio.fields)) as stand_in:
        yield stand_in


def use(model_settings: Path, url: str, **table) -> None:
    content = {
        "version": 1,
        "sources": {"claude": True, "local": True},
        "local": {"base_url": url},
        "abliterated": table,
    }
    model_settings.write_text(json.dumps(content))


async def with_local(daemon) -> FakeAdapter:
    local = FakeAdapter()
    local.guards_abliterated = True  # As U3b's will, once its gate and start do their part.
    daemon.adapter = RoutingAdapter(
        {Source.CLAUDE: ClaudeAdapter(daemon.factory), Source.LOCAL: local}
    )
    await daemon.crash_and_restart()
    return local


async def make(daemon, repo: Path, model: str) -> str:
    made = await daemon.call("create_manager", repo=str(repo), prompt="a", model=f"local/{model}")
    await daemon.wait_for_state(made["id"], "idle")
    return made["id"]


async def test_a_move_to_or_from_an_abliterated_model_restarts_from_notes(
    daemon, repo: Path, model_settings, server
) -> None:
    pins = {f"local/{HERETIC}": await pinned(model_settings, server.url)}
    use(model_settings, server.url, pins=pins)
    local = await with_local(daemon)
    agent = await make(daemon, repo, NORMAL)

    with pytest.raises(DaemonRequestError, match="Use the model menu to restart it"):
        await daemon.call("set_model", agent=agent, model=f"local/{HERETIC}")
    options = await daemon.call("switch_options", agent=agent)
    [row] = [o for g in options["groups"] for o in g["options"] if o["ref"] == f"local/{HERETIC}"]
    assert (row["how"], row["refused"]) == ("restart", None)
    assert row["note"].startswith("Restarts from notes.")

    for target in (HERETIC, NORMAL):
        started = await daemon.call("switch_model", agent=agent, model=f"local/{target}")
        assert started["state"] == "started"
        await daemon.until(lambda: daemon.manager.session(agent).hold is None)
        assert daemon.manager.session(agent).record.model == f"local/{target}"
        await daemon.wait_for_state(agent, "idle")

    assert [s.spec.is_abliterated for s in local.sessions] == [False, True, False]
    assert all(s.spec.resume is None for s in local.sessions)


async def test_a_changed_file_leaves_the_old_agent_untouched(
    daemon, repo: Path, model_settings, server, studio
) -> None:
    pins = {f"local/{HERETIC}": await pinned(model_settings, server.url)}
    use(model_settings, server.url, pins=pins)
    local = await with_local(daemon)
    agent = await make(daemon, repo, NORMAL)
    (studio.models / "someone" / "r" / "m.gguf").write_bytes(
        b"GGUF" + b"y" * 36
    )  # Same size, other bytes.

    await daemon.call("switch_model", agent=agent, model=f"local/{HERETIC}")
    session = daemon.manager.session(agent)
    await daemon.until(lambda: session.hold is None)

    assert "file changed" in session.switch_note.text
    [old] = local.sessions
    assert session.agent is old and session.record.model == f"local/{NORMAL}"
    assert len(old.prompts) == 1  # Not even asked for notes.
    with pytest.raises(SessionError, match="file changed"):
        model = f"local/{HERETIC}"
        await start_again(daemon.manager, session, model, "why", "prompt")
    assert session.agent is old


async def test_a_helper_of_an_opted_in_job_gets_the_version_that_is_on(
    daemon, repo: Path, model_settings, server
) -> None:
    pin = PIN | {"normal": f"local/{NORMAL}"}
    table = {"pins": {f"local/{HERETIC}": pin}, "variant": {f"local/{NORMAL}": f"local/{HERETIC}"}}
    use(model_settings, server.url, **table, write_roles=["building"])
    local = await with_local(daemon)
    parent = await make(daemon, repo, NORMAL)

    made = await start_helper(
        daemon.manager, parent, HelperAsk("building", "do it", model=f"local/{NORMAL}")
    )
    await daemon.until(lambda: len(local.sessions) == 2)

    spec = local.sessions[-1].spec
    assert (spec.role, spec.job, spec.model) == ("helper", "building", HERETIC)
    assert "Abliterated version" in daemon.manager.session(made["id"]).record.model_why
    assert limits_now(spec, limits_for(spec.role)) == limits_for(spec.role)
    use(model_settings, server.url, **table)  # Turned off: the running agent is cut at once.
    assert limits_now(spec, limits_for(spec.role)).allowed == READING_TOOLS


async def test_a_live_switch_never_reaches_a_disguised_file(
    daemon, repo: Path, model_settings, server, studio
) -> None:
    studio.add("innocent", {"x-heretic.gguf": 40}, repo="other")
    server.models.append("innocent")
    use(model_settings, server.url)
    await with_local(daemon)
    agent = await make(daemon, repo, NORMAL)

    for op in ("set_model", "switch_model"):
        with pytest.raises(DaemonRequestError, match="under a normal name"):
            await daemon.call(op, agent=agent, model="local/innocent")

    assert daemon.manager.session(agent).record.model == f"local/{NORMAL}"


async def test_an_abliterated_start_says_it_is_checking_the_file(
    daemon, repo: Path, model_settings, server, monkeypatch
) -> None:
    release, real = asyncio.Event(), FakeAgentSession.start

    async def slow(self) -> None:
        await release.wait()
        await real(self)

    monkeypatch.setattr(FakeAgentSession, "start", slow)
    use(model_settings, server.url, pins={f"local/{HERETIC}": PIN})
    await with_local(daemon)
    made = await daemon.call("create_manager", repo=str(repo), prompt="a", model=f"local/{HERETIC}")

    status = await daemon.call("status", id=made["id"])
    assert status["current_task"] == "Checking the model file"
    release.set()
    await daemon.wait_for_state(made["id"], "idle")
    assert (await daemon.call("status", id=made["id"]))["current_task"] is None


async def test_a_review_keeps_the_picked_model_when_the_version_ranks_below_it(
    model_settings, monkeypatch
) -> None:
    pin = PIN | {"normal": f"local/{NORMAL}"}
    table = {"pins": {f"local/{HERETIC}": pin}, "variant": {f"local/{NORMAL}": f"local/{HERETIC}"}}
    use(model_settings, "http://127.0.0.1:1", **table)
    monkeypatch.setattr(
        choose, "builder_strength", lambda ref, _: 5 if "heretic" in ref.model else 4
    )

    assert choose.helper_model(f"local/{NORMAL}", "planning").model == f"local/{HERETIC}"
    assert choose.helper_model(f"local/{NORMAL}", "reviewing").model == f"local/{NORMAL}"


async def test_failed_pin_leaves_old_agent_running(
    daemon, repo: Path, model_settings, server
) -> None:
    use(model_settings, server.url)
    await with_local(daemon)
    agent = await make(daemon, repo, NORMAL)

    with pytest.raises(DaemonRequestError, match="isn't pinned"):
        await daemon.call("switch_model", agent=agent, model=f"local/{HERETIC}")

    status = await daemon.call("status", id=agent)
    assert (status["state"], status["model"]) == ("idle", f"local/{NORMAL}")


async def test_a_new_manager_gets_the_version_that_is_on(
    daemon, repo: Path, model_settings, server
) -> None:
    pin = PIN | {"normal": f"local/{NORMAL}"}
    table = {"pins": {f"local/{HERETIC}": pin}, "variant": {f"local/{NORMAL}": f"local/{HERETIC}"}}
    use(model_settings, server.url, **table)
    await with_local(daemon)
    kept = await daemon.call("create_manager", repo=str(repo), prompt="a", model=f"local/{NORMAL}")
    use(model_settings, server.url, **table, write_roles=["manager"])
    swapped = await daemon.call(
        "create_manager", repo=str(repo), prompt="a", model=f"local/{NORMAL}"
    )

    assert kept["model"] == f"local/{NORMAL}" and "may not use" in kept["model_why"]
    assert swapped["model"] == f"local/{HERETIC}"
    assert swapped["model_label"] == f"{HERETIC}, local, Abliterated"


async def test_an_adapter_that_does_not_guard_never_opens_one(
    daemon, repo: Path, model_settings, server
) -> None:
    use(model_settings, server.url, pins={f"local/{HERETIC}": PIN})
    local = await with_local(daemon)
    local.guards_abliterated = False

    with pytest.raises(DaemonRequestError, match="Abliterated models aren't supported yet"):
        await make(daemon, repo, HERETIC)

    assert local.sessions == []


async def test_hash_does_not_block_the_daemon(
    daemon, model_settings, server, studio, monkeypatch
) -> None:
    release = threading.Event()
    real = hashing._hash

    def slow(file, stop):
        release.wait(10)
        return real(file, stop)

    monkeypatch.setattr(hashing, "_hash", slow)
    use(model_settings, server.url)
    model = f"local/{HERETIC}"

    started = await daemon.call("pin_check", model=model, action="start")
    listed = await asyncio.wait_for(daemon.call("list_models"), 5)

    assert started["state"] == "checking" and _pin_of(listed)["state"] == "checking"
    release.set()
    for _ in range(100):
        found = (await daemon.call("pin_check", model=model, action="result"))["entry"]
        if found:
            break
        await asyncio.sleep(0.05)
    shown = _pin_of(await daemon.call("list_models"))
    assert shown["state"] == "to_approve" and shown["file"] == "m.gguf"
    assert shown["sha256"] == found["files"][0]["sha256"] and str(studio.models) not in str(shown)

    # The console writes it; the daemon then reads it as pinned.
    use(model_settings, server.url, pins={model: found})
    assert _pin_of(await daemon.call("list_models"))["state"] == "pinned"


async def test_stop_drops_a_check(daemon, model_settings, server) -> None:
    use(model_settings, server.url)
    model = f"local/{HERETIC}"
    await daemon.call("pin_check", model=model, action="start")

    stopped = await daemon.call("pin_check", model=model, action="stop")

    assert stopped["state"] == "none"
    with pytest.raises(DaemonRequestError):
        await daemon.call("pin_check", model="opus", action="start")


async def pinned(model_settings: Path, url: str) -> dict:
    """The pin the owner would approve for HERETIC's file."""
    use(model_settings, url)
    return await build_pin(parse_ref(f"local/{HERETIC}"), load_choices(), [NORMAL, HERETIC])


def _pin_of(listed: dict) -> dict:
    local = next(source for source in listed["sources"] if source["source"] == "local")
    return next(m["pin"] for m in local["models"] if m["ref"] == f"local/{HERETIC}")
