"""The desktop door's skills: the list, one reaching main framed, and no way to a command."""

import asyncio
import json

from fakes.fake_commands import FakeDaemonClient

from signal_console.paths import DESKTOP_KEY_HEADER

SKILLS = "/api/desktop/skills"
RUN = "/api/desktop/skill"


async def test_a_shell_lists_and_runs_skills_but_no_commands(console, monkeypatch, tmp_path):
    folder = tmp_path / "repo" / ".claude" / "skills" / "demo"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: demo\ndescription: Says hi.\n---\n")
    monkeypatch.setattr("signal_console.server.routes.desktop.skills.REPO_ROOT", tmp_path / "repo")
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "nohome")
    monkeypatch.setattr(console.services.daemon, "commands", FakeDaemonClient().commands)

    assert (await console.client.get(SKILLS)).status == 403
    console.services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}
    reply = await console.client.get(SKILLS, headers=headers)
    [skill] = (await reply.json())["skills"]
    assert (skill["name"], skill["path"]) == ("demo", str(folder))

    for body in (
        {"name": "clear", "path": str(folder)},
        {"name": "clear"},
        {"name": "demo", "path": str(tmp_path)},
    ):
        assert (await console.client.post(RUN, json=body, headers=headers)).status == 400
    ops = [op for op, _ in console.daemon.requests]
    assert "clear" not in ops and "send" not in ops

    body = {"name": "demo", "path": str(folder), "args": "now"}
    assert (await console.client.post(RUN, json=body, headers=headers)).status == 202
    for _ in range(200):  # delivered in the background
        if any(op == "send" for op, _ in console.daemon.requests):
            break
        await asyncio.sleep(0.01)
    prompt = dict(console.daemon.requests)["send"]["prompt"]
    assert f"source: {json.dumps(str(folder))}" in prompt and 'arguments: "now"' in prompt


async def test_a_private_or_missing_agents_skill_is_refused_unframed(
    console, monkeypatch, tmp_path
):
    folder = tmp_path / "repo" / ".claude" / "skills" / "demo"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: demo\ndescription: Says hi.\n---\n")
    monkeypatch.setattr("signal_console.server.routes.desktop.skills.REPO_ROOT", tmp_path / "repo")
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path / "nohome")
    monkeypatch.setattr(console.services.daemon, "commands", FakeDaemonClient().commands)
    console.daemon.tree["managers"] = [{"id": "s-p", "is_private": True}]
    console.services.desktop_key.enable()
    headers = {DESKTOP_KEY_HEADER: console.services.desktop_key.path.read_text()}

    for agent in ("s-p", "s-gone"):
        body = {"name": "demo", "path": str(folder), "args": "PELICAN", "agent": agent}
        reply = await console.client.post(RUN, json=body, headers=headers)
        assert reply.status == 400, agent
        assert "PELICAN" not in await reply.text()

    await asyncio.sleep(0.05)
    assert not [op for op, _ in console.daemon.requests if op in ("send", "ensure_main")]
