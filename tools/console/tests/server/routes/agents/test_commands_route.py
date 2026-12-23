"""The command routes: the merged list, a framed skill reaching main, and a refusal as a 400,
and nothing of a private agent's skill or command leaving."""

import asyncio
import json

import pytest
from fakes.fake_commands import AGENT, FakeDaemonClient

LIST = "/api/agent/commands"
RUN = "/api/agent/command"
CANARY = "PELICAN-7731"


def use_fake_catalog(console, monkeypatch, tmp_path):
    """Skills in a temp repo, and the daemon client's command ops answered by the fake."""
    skill = tmp_path / "repo" / ".claude" / "skills" / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: demo\ndescription: hi\n---\n")
    monkeypatch.setattr("signal_console.server.routes.agents.commands.REPO_ROOT", tmp_path / "repo")
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "nohome")
    fake = FakeDaemonClient()
    monkeypatch.setattr(console.services.daemon, "commands", fake.commands)
    return skill


async def test_list_merges_commands_and_skills(console, monkeypatch, tmp_path):
    use_fake_catalog(console, monkeypatch, tmp_path)
    response = await console.client.get(f"{LIST}?agent={AGENT}", headers=console.page_headers())
    rows = (await response.json())["commands"]
    assert [r["kind"] for r in rows][-1] == "skill"
    assert {"clear", "review", "demo"} <= {r["name"] for r in rows}


async def test_run_frames_a_skill_to_main_and_refuses_the_unknown(console, monkeypatch, tmp_path):
    skill = use_fake_catalog(console, monkeypatch, tmp_path)
    console.daemon.tree["managers"] = [{"id": AGENT}]  # One the tree lacks is refused.
    body = {"agent": AGENT, "name": "demo", "args": "now", "source": str(skill)}
    response = await console.client.post(RUN, json=body, headers=console.page_headers())
    assert response.status == 202
    for _ in range(200):  # delivered in the background
        if any(op == "send" for op, _ in console.daemon.requests):
            break
        await asyncio.sleep(0.01)
    sent = dict(console.daemon.requests)["send"]["prompt"]
    assert f"source: {json.dumps(str(skill))}" in sent and "unique: yes" in sent

    body = {"agent": AGENT, "name": "nope"}
    response = await console.client.post(RUN, json=body, headers=console.page_headers())
    assert response.status == 400


@pytest.mark.parametrize(("name", "picked"), [("demo", True), ("demo", False), ("review", False)])
async def test_a_private_agents_skill_or_command_goes_nowhere(
    console, monkeypatch, tmp_path, caplog, name, picked
):
    skill = use_fake_catalog(console, monkeypatch, tmp_path)
    tree = {"main": None, "managers": [{"id": AGENT, "name": "notes", "is_private": True}]}

    async def call(op, args=None):
        return tree

    monkeypatch.setattr(console.services.daemon, "call", call)
    published = []
    publish = console.services.events.publish
    monkeypatch.setattr(
        console.services.events,
        "publish",
        lambda event, data: (published.append((event, data)), publish(event, data)),
    )
    body = {"agent": AGENT, "name": name, "args": CANARY}
    if picked:
        body["source"] = str(skill)

    response = await console.client.post(RUN, json=body, headers=console.page_headers())

    assert response.status == 400
    assert "private job" in (await response.json())["error"]
    await asyncio.sleep(0.05)  # A delivery would run in the background.
    assert console.daemon.requests == [] and console.daemon.spawns == 0  # Nothing for Main.
    history = console.state_dir / "history.jsonl"
    assert not history.exists() or CANARY not in history.read_text(encoding="utf-8")
    assert published == []  # So no phone event either.
    assert CANARY not in caplog.text
