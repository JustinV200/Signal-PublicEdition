"""skill-import: only the reviewed hash is sent, and the import goes once the daemon has it."""

import pytest

from signal_console.server.routes.rooms.writes import skill_import
from signal_console.skills import imports
from signal_console.skills.imports.pending import PendingStore
from signal_console.skills.imports.snapshot import read_tree

ROOM = "ab" * 32
ROUTE = f"/api/rooms/{ROOM}/skill-import"


@pytest.fixture
async def waiting(tmp_path, monkeypatch):
    """A reviewed import called `tidy`; returns (context, its digest)."""
    source = tmp_path / "source"
    source.mkdir()
    (source / "SKILL.md").write_text("---\nname: tidy\ndescription: d\n---\nTidy up.\n")
    context = imports.ImportContext(
        pending=PendingStore(tmp_path / "pending"),
        repo_root=tmp_path,
        home=tmp_path,
        commands=None,
        confirm=None,
        run_git=None,
    )
    context.pending.save("tidy", read_tree(source), "a folder")
    review = await imports.open_review(context, "tidy")
    monkeypatch.setattr(skill_import, "context_for", lambda request: context)
    return context, review["digest"]


async def test_the_reviewed_copy_is_sent_and_discarded(rooms_page, rooms_daemon, waiting):
    context, digest = waiting
    rooms_daemon.answer("/skills/import", {"name": "tidy", "digest": digest, "file_count": 1})
    reply = await rooms_page.post(ROUTE, {"name": "tidy", "digest": digest, "replace": True})
    assert reply.status == 200
    sent = rooms_daemon.bodies("/skills/import")[0]
    assert sent.pop("folder").endswith("skill")
    assert sent == {"room": ROOM, "name": "tidy", "digest": digest, "replace": True}
    assert context.pending.names() == []


@pytest.mark.parametrize("change", ["digest", "files"])
async def test_a_changed_skill_brings_the_review_back(rooms_page, rooms_daemon, waiting, change):
    context, digest = waiting
    if change == "files":
        (context.pending.root / "tidy" / "skill" / "SKILL.md").write_text("other")
    else:
        digest = "0" * 64
    reply = await rooms_page.post(ROUTE, {"name": "tidy", "digest": digest})
    got = await reply.json()
    assert (reply.status, got["code"], got["review"]["name"]) == (409, "skill_changed", "tidy")
    assert rooms_daemon.calls == []


@pytest.mark.parametrize(
    ("said", "code"),
    [
        ("This room already has a 'tidy' skill.", "skill_taken"),
        ("The folder changed since you reviewed it. Review it again.", "skill_changed"),
    ],
)
async def test_a_refusal_keeps_the_import(rooms_page, rooms_daemon, waiting, said, code):
    context, digest = waiting
    rooms_daemon.refuse("/skills/import", said)
    got = await (await rooms_page.post(ROUTE, {"name": "tidy", "digest": digest})).json()
    assert (got["code"], "review" in got) == (code, code == "skill_changed")
    assert context.pending.names() == ["tidy"]
