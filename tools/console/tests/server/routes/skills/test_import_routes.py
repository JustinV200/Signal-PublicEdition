"""The import, review and Approve routes end to end over HTTP, with a fake dialog that denies."""

from fakes.skill_imports import ImportEnv, write_skill

from signal_console.skills import imports


async def test_import_review_and_a_denied_approve_install_nothing(console, tmp_path, monkeypatch):
    env = ImportEnv(tmp_path / "imports", allow=False)
    (env.repo / ".claude" / "skills").mkdir(parents=True)
    monkeypatch.setattr(imports, "default_context", lambda daemon: env.context())
    source = write_skill(env.tmp / "src" / "demo", "demo")
    post = console.client.post
    headers = console.page_headers()

    imported = await post(
        "/api/skills/import", json={"kind": "folder", "source": str(source)}, headers=headers
    )
    review = await post("/api/skills/review", json={"name": "demo"}, headers=headers)
    digest = (await review.json())["digest"]
    approved = await post(
        "/api/skills/approve", json={"name": "demo", "digest": digest}, headers=headers
    )
    pending = await console.client.get("/api/skills/pending", headers=headers)

    assert imported.status == 200
    assert (await approved.json())["installed"] is False
    assert len(env.dialogs) == 1
    assert not (env.user_skills / "demo").exists()
    assert [row["name"] for row in (await pending.json())["pending"]] == ["demo"]


async def test_a_refused_import_is_a_409_with_the_reason(console, tmp_path, monkeypatch):
    env = ImportEnv(tmp_path / "imports")
    monkeypatch.setattr(imports, "default_context", lambda daemon: env.context())

    response = await console.client.post(
        "/api/skills/import",
        json={"kind": "git", "source": "ssh://git@github.com/x/y.git"},
        headers=console.page_headers(),
    )

    assert response.status == 409
    assert "https" in (await response.json())["error"]
