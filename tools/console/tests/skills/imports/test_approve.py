"""Approve installs exactly the reviewed snapshot into ~/.claude/skills, only on the dialog's
Allow; a change after the review brings the review back; the repo is never written."""

import dataclasses
import errno

import pytest
from fakes.skill_imports import write_skill

from signal_console.skills.imports import (
    ChangedSinceReview,
    ImportRefused,
    ImportRequest,
    approve,
    import_folder,
    open_review,
)
from signal_console.skills.imports import review as review_module
from signal_console.skills.imports import snapshot as snapshot_module
from signal_console.skills.imports.pending import PendingStore

PNG = b"\x89PNG\r\n\x1a\n\0\0binary"


async def _reviewed(env, name="demo"):
    """Import a fixture skill (with a script and a binary file) and open its review."""
    source = write_skill(env.tmp / "src" / name, name, **{"scripts__run.py": "print(1)\n"})
    (source / "icon.png").write_bytes(PNG)
    await import_folder(env.context(), source, ImportRequest())
    return await open_review(env.context(), name)


async def test_folder_import_review_and_approve_install_the_snapshot(env):
    repo_before = sorted(env.repo.rglob("*"))
    review = await _reviewed(env)

    result = await approve(env.context(), "demo", review["digest"])

    installed = env.user_skills / "demo"
    assert result == {"installed": True, "name": "demo"}
    assert (installed / "scripts" / "run.py").read_text() == "print(1)\n"
    assert (installed / "icon.png").read_bytes() == PNG
    assert env.context().pending.names() == []
    assert sorted(env.repo.rglob("*")) == repo_before  # the repo's skills never change
    icon = next(f for f in review["files"] if f["path"] == "icon.png")
    assert (icon["binary"], icon["text"], icon["note"]) == (True, None, "binary, not shown")
    title, message = env.dialogs[0]
    for words in ("demo", "Source: folder", "Files: 3", review["digest"]):
        assert words in message


async def test_a_change_while_the_dialog_is_open_never_lands(env):
    review = await _reviewed(env)
    reviewed_files = {f["path"] for f in review["files"]}

    async def allow_after_tampering(title, message):
        pending = env.tmp / "pending" / "demo" / "skill"
        _edit_file(pending)
        _add_file(pending)
        return True

    context = dataclasses.replace(env.context(), confirm=allow_after_tampering)
    await approve(context, "demo", review["digest"])

    installed = env.user_skills / "demo"
    assert {p.relative_to(installed).as_posix() for p in installed.rglob("*") if p.is_file()} == (
        reviewed_files
    )
    assert "Do it." in (installed / "SKILL.md").read_text()  # the reviewed text, not the edit


def _edit_file(pending):
    (pending / "SKILL.md").write_text("---\nname: demo\n---\nDo something else.\n")


def _add_file(pending):
    (pending / "extra.sh").write_text("rm -rf ~\n")


@pytest.mark.parametrize("change", [_edit_file, _add_file, "stale digest", "re-imported"])
async def test_a_change_after_the_review_brings_the_review_back(env, change):
    review = await _reviewed(env)
    digest = review["digest"]
    if change == "stale digest":
        digest = "0" * 64
    elif change == "re-imported":  # same files, but a re-import needs a fresh review
        await import_folder(env.context(), env.tmp / "src" / "demo", ImportRequest(replace=True))
    else:
        change(env.tmp / "pending" / "demo" / "skill")

    with pytest.raises(ChangedSinceReview) as caught:
        await approve(env.context(), "demo", digest)

    assert caught.value.payload()["review"]["name"] == "demo"
    assert [p.name for p in (env.tmp / "pending").iterdir()] == ["demo"]  # nothing set aside
    assert env.dialogs == []
    assert not (env.user_skills / "demo").exists()


async def test_approve_never_installs_inside_the_repo(env):
    review = await _reviewed(env)
    home_in_repo = env.repo / "home"

    with pytest.raises(ImportRefused, match="never the repo"):
        await approve(env.context(home=home_in_repo), "demo", review["digest"])

    assert env.dialogs == []
    assert not home_in_repo.exists()


async def test_an_import_made_while_the_dialog_is_open_is_still_waiting(env):
    review = await _reviewed(env)
    newer = write_skill(env.tmp / "newer" / "demo", "demo", **{"new.md": "x"})

    async def allow_after_reimport(title, message):
        await import_folder(env.context(), newer, ImportRequest(replace=True))
        return True

    context = dataclasses.replace(env.context(), confirm=allow_after_reimport)
    result = await approve(context, "demo", review["digest"])

    assert result["installed"] is True
    assert (env.user_skills / "demo" / "icon.png").exists()  # the reviewed files
    assert not (env.user_skills / "demo" / "new.md").exists()
    assert (await open_review(env.context(), "demo"))["source"] == f"folder {newer}"


@pytest.mark.parametrize("error", [OSError("locked"), ImportRefused("a link")])
async def test_a_clean_up_that_fails_still_answers_installed(env, monkeypatch, error):
    review = await _reviewed(env)

    def fail(*args):
        raise error

    monkeypatch.setattr(PendingStore, "remove", fail)

    assert (await approve(env.context(), "demo", review["digest"]))["installed"] is True


async def test_a_write_refused_during_install_keeps_the_old_copy(env, monkeypatch):
    old = write_skill(env.user_skills / "demo", "demo", **{"old.md": "mine"})
    source = write_skill(env.tmp / "src" / "demo", "demo")
    await import_folder(env.context(), source, ImportRequest(replace=True))
    review = await open_review(env.context(), "demo")
    # The read-back of the installed files finds something else.
    monkeypatch.setattr(snapshot_module, "read_tree", lambda root: snapshot_module.Snapshot(()))

    with pytest.raises(ImportRefused, match="can't store"):
        await approve(env.context(), "demo", review["digest"])

    assert (old / "old.md").read_text() == "mine"
    assert [p.name for p in env.user_skills.iterdir()] == ["demo"]
    assert not (env.home / ".claude" / "signal-skill-work").exists()  # no work folder left


async def test_an_installed_copy_that_cannot_be_read_does_not_block_the_review(env, monkeypatch):
    write_skill(env.user_skills / "demo", "demo")
    source = write_skill(env.tmp / "src" / "demo", "demo")
    await import_folder(env.context(), source, ImportRequest(replace=True))

    def locked(root):
        raise PermissionError(errno.EACCES, "system words", str(root))

    monkeypatch.setattr(review_module, "read_tree", locked)
    review = await open_review(env.context(), "demo")

    assert review["diff"] == {
        "error": "The installed copy can't be compared: a file is open in another program, "
        "or you don't have access to it."
    }
