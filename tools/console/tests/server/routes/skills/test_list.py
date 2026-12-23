"""GET /api/skills: lists fixture skills with their source (a missing home folder is fine)."""

from pathlib import Path

from signal_console.server.tool_pages.frame.registry import ToolFacts

PATH = "/api/skills"


async def test_skills_route_lists_skills_with_source(console, tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    skill = repo / ".claude" / "skills" / "demo"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("---\nname: demo\ndescription: <b>hi</b>\n---\n")
    monkeypatch.setattr("signal_console.server.routes.skills.list.REPO_ROOT", repo)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "nohome")

    response = await console.client.get(PATH, headers=console.page_headers())

    rows = (await response.json())["skills"]
    assert [(r["name"], r["source"], r["description"]) for r in rows] == [("demo", "repo", "hi")]


async def test_skills_route_labels_a_tool_skill_with_its_tool(console, tmp_path, monkeypatch):
    home = tmp_path / "home"
    for name in ("whiteboard-design", "mine"):
        folder = home / ".claude" / "skills" / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"---\nname: {name}\ndescription: d\n---\n")
    repo = tmp_path / "repo"
    repo.mkdir()
    fake_registry = {
        "whiteboard": ToolFacts((), (), (), "Projector whiteboard", skills=("whiteboard-design",))
    }
    monkeypatch.setattr(Path, "home", lambda: home)
    monkeypatch.setattr("signal_console.server.routes.skills.list.REPO_ROOT", repo)
    monkeypatch.setattr(
        "signal_console.server.routes.skills.list.load_registry", lambda: fake_registry
    )

    response = await console.client.get(PATH, headers=console.page_headers())

    rows = (await response.json())["skills"]
    assert {r["name"]: r["installedWith"] for r in rows} == {
        "whiteboard-design": "Projector whiteboard",
        "mine": "",
    }
