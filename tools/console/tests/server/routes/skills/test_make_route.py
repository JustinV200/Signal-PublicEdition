"""POST /api/skills/make, and the route guard that turns a disk error into a 409 with a reason."""

import asyncio

import pytest
from fakes.skill_imports import ImportEnv, write_skill

from signal_console.server.routes.skills import make as make_route
from signal_console.skills import imports


async def test_make_is_refused_without_skill_creator_then_runs_one_at_a_time(
    console, tmp_path, monkeypatch
):
    env = ImportEnv(tmp_path / "imports")
    (env.repo / ".claude" / "skills").mkdir(parents=True)
    monkeypatch.setattr(imports, "default_context", lambda daemon: env.context())
    post, headers = console.client.post, console.page_headers()

    refused = await post("/api/skills/make", json={"idea": "a pdf skill"}, headers=headers)
    assert refused.status == 409
    assert "Import" in (await refused.json())["error"]

    write_skill(env.repo / ".claude" / "skills" / "skill-creator", "skill-creator")
    try:
        # Two quick POSTs (a double click): exactly one may start a run and send a frame.
        replies = await asyncio.gather(
            *(post("/api/skills/make", json={"idea": "a pdf skill"}, headers=headers) for _ in "ab")
        )
        await asyncio.sleep(0.2)  # let the dispatcher deliver the frame
        assert sorted(reply.status for reply in replies) == [202, 409]
        sent = [args for op, args in console.daemon.requests if op == "send"]
        assert len(sent) == 1 and "scratch: yes" in sent[0]["prompt"]
    finally:
        await make_route.cancel_watches(console.client.app)
        assert not make_route._WATCHES


async def test_a_disk_error_reaches_the_page_as_a_409_with_its_reason(console, monkeypatch):
    async def fail(*args):
        raise PermissionError(13, "Access is denied", r"C:\secret\place")

    monkeypatch.setattr(imports, "import_folder", fail)

    response = await console.client.post(
        "/api/skills/import",
        json={"kind": "folder", "source": "C:\\x"},
        headers=console.page_headers(),
    )

    body = await response.json()
    assert response.status == 409
    assert "you don't have access" in body["error"] and "secret" not in body["error"]


@pytest.mark.parametrize(("agent", "status"), [("s1", 200), ("m1", 409)])
async def test_stop_removes_only_a_scratch_manager(console, agent, status):
    console.daemon.tree = {
        "main": {"id": "main-id", "is_live": True},
        "managers": [{"id": "s1", "scratch": True}, {"id": "m1", "scratch": False}],
    }

    response = await console.client.post(
        "/api/skills/make/stop", json={"agent": agent}, headers=console.page_headers()
    )

    removed = [args for op, args in console.daemon.requests if op == "remove_agent"]
    assert response.status == status
    assert removed == ([{"id": "s1"}] if status == 200 else [])
    if status == 409:
        assert "wasn't stopped" in (await response.json())["error"]
