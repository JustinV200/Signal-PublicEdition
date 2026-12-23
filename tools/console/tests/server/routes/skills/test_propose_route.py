"""`POST /api/local/skills/propose`: a folder lands under Not approved, a feed note is kept,
and a second submit of the same name is a 409 clash that offers replacing."""

from fakes.skill_imports import ImportEnv, write_skill

from signal_console.local_api import SKILLS_PROPOSE_PATH
from signal_console.skills import imports


async def test_propose_quarantines_the_folder_and_a_second_is_a_name_clash(
    console, tmp_path, monkeypatch
):
    env = ImportEnv(tmp_path / "imports")
    (env.repo / ".claude" / "skills").mkdir(parents=True)
    monkeypatch.setattr(imports, "default_context", lambda daemon: env.context())
    source = write_skill(env.tmp / "src" / ".signal-skill-draft" / "demo", "demo")
    # The local key only, no Origin: how `console skills propose` calls.
    headers = {"X-Console-Key": console.services.local_key}
    post = console.client.post

    first = await post(SKILLS_PROPOSE_PATH, json={"folder": str(source)}, headers=headers)
    second = await post(SKILLS_PROPOSE_PATH, json={"folder": str(source)}, headers=headers)

    assert first.status == 200
    assert (await first.json())["name"] == "demo"
    assert "demo" in env.context().pending.names()
    assert "'demo'" in (tmp_path / "history.jsonl").read_text(encoding="utf-8")
    assert second.status == 409
    assert (await second.json())["clash"]["canReplace"] is True
