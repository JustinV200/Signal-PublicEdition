"""What is left on disk when installing fails: the old copy is never lost, nothing unfinished
lies in the skills folder, what stays behind is named, and no path too long to delete is made."""

import os
import sys
from pathlib import Path

import pytest
from fakes.skill_imports import write_skill

from signal_console.skills.imports import (
    ImportRefused,
    ImportRequest,
    approve,
    import_folder,
    open_review,
)
from signal_console.skills.imports import pending as pending_module
from signal_console.skills.imports.approve import install
from signal_console.skills.imports.snapshot import SkillFile, Snapshot

# By its module name: the package's `approve` function hides the attribute.
approve_module = sys.modules["signal_console.skills.imports.approve"]
WINDOWS_ONLY = pytest.mark.skipif(os.name != "nt", reason="Windows holds and path limits")
NEW = Snapshot((SkillFile("SKILL.md", b"new"), SkillFile("run.py", b"new")))


def _installed(env):
    """An installed skill called demo, with a file of the owner's own."""
    return write_skill(env.user_skills / "demo", "demo", **{"mine.md": "mine"})


def _names(env):
    return sorted(p.name for p in env.user_skills.iterdir())


def _work_root(env):
    """Where unfinished copies live, beside the skills folder."""
    return env.home / ".claude" / "signal-skill-work"


def _with_path_of(length, folder):
    """A snapshot whose one file's full path under `folder` is `length` long."""
    return Snapshot((SkillFile("f" * (length - len(str(folder)) - 1), b"x"),))


@WINDOWS_ONLY
async def test_install_refuses_a_path_too_long_under_the_final_name(env):
    # 260 under the installed name; the work folder's shorter name would take it.
    target = env.user_skills / ("a" * 64)

    with pytest.raises(ImportRefused, match="too long"):
        install(_with_path_of(260, target), target)

    assert list(env.user_skills.iterdir()) == []
    assert not _work_root(env).exists()


@WINDOWS_ONLY
async def test_a_skill_at_the_path_limit_can_still_be_replaced(env):
    target = env.user_skills / "demo"
    longest = _with_path_of(259, _work_root(env) / ("0" * 16) / "new")

    install(longest, target)
    install(longest, target)  # moves the first copy aside, then deletes it

    assert _names(env) == ["demo"]
    assert not _work_root(env).exists()


@WINDOWS_ONLY
async def test_an_installed_copy_too_long_to_move_aside_is_left_alone(env):
    target = _installed(env)
    # Placed by hand: fits under "demo", not under the longer name it would be moved to.
    long_file = target / ("a" * (259 - len(str(target)) - 1))
    long_file.write_text("x")

    with pytest.raises(ImportRefused, match="too long to move aside"):
        install(NEW, target)

    assert _names(env) == ["demo"]
    assert long_file.exists() and (target / "SKILL.md").exists()


async def test_an_old_copy_that_cannot_be_deleted_still_answers_installed(env, monkeypatch):
    _installed(env)
    source = write_skill(env.tmp / "src" / "demo", "demo")
    await import_folder(env.context(), source, ImportRequest(replace=True))
    review = await open_review(env.context(), "demo")
    real = pending_module.remove_tree

    def held(path):
        if path.parent == _work_root(env):
            raise PermissionError(13, "held")
        real(path)

    monkeypatch.setattr(pending_module, "remove_tree", held)
    result = await approve(env.context(), "demo", review["digest"])

    [work] = _work_root(env).iterdir()
    assert (result["installed"], _names(env)) == (True, ["demo"])
    assert f"{work.name} in signal-skill-work, in your .claude folder" in result["note"]


@WINDOWS_ONLY
async def test_a_work_folder_that_cannot_be_deleted_is_named_and_cannot_load(env, monkeypatch):
    target = _installed(env)
    real = approve_module.write_tree
    held = []

    def write_and_hold(snapshot, destination, lands_at):
        real(snapshot, destination, lands_at)
        held.append(open(destination / "run.py", "rb"))  # noqa: SIM115 (held, as a scanner might)

    monkeypatch.setattr(approve_module, "write_tree", write_and_hold)
    try:
        with pytest.raises(ImportRefused, match="A work folder couldn.t be deleted") as caught:
            install(NEW, target)
    finally:
        held[0].close()

    [work] = _work_root(env).iterdir()
    assert _names(env) == ["demo"] and (target / "mine.md").exists()
    assert f"{work.name} in signal-skill-work" in str(caught.value)


async def test_an_old_copy_that_cannot_be_put_back_is_kept_and_named(env, monkeypatch):
    target = _installed(env)
    real = Path.rename

    def rename(self, destination):
        if self.name in ("new", "old"):  # neither the new copy nor the old one moves
            raise PermissionError(13, "held")
        return real(self, destination)

    monkeypatch.setattr(Path, "rename", rename)

    with pytest.raises(ImportRefused, match="Your old copy couldn.t be put back") as caught:
        install(NEW, target)

    [work] = _work_root(env).iterdir()
    assert _names(env) == [] and [p.name for p in work.iterdir()] == ["old"]
    assert f"{work.name}\\old in signal-skill-work" in str(caught.value)
    assert (work / "old" / "mine.md").read_text() == "mine"


@pytest.mark.parametrize("linked", ["skills", "skills/demo", "signal-skill-work"])
async def test_a_linked_folder_is_refused_without_its_path(env, linked):
    real = write_skill(env.tmp / "elsewhere", "demo")
    link = env.home / ".claude" / linked
    link.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":  # a junction needs no privilege; a symlink does
        import _winapi

        _winapi.CreateJunction(str(real), str(link))
    else:
        os.symlink(real, link, target_is_directory=True)

    with pytest.raises(ImportRefused, match="is a link") as caught:
        install(NEW, env.user_skills / "demo")

    assert env.tmp.name not in str(caught.value)
    assert [p.name for p in real.iterdir()] == ["SKILL.md"]  # nothing written through it


class _Killed(BaseException):
    """Stands for the console being killed: nothing catches it, so nothing is tidied."""


@pytest.mark.parametrize("moment", ["writing", "between the renames"])
async def test_what_a_killed_install_leaves_does_not_block_the_name(env, monkeypatch, moment):
    _installed(env)
    real_write, real_rename = approve_module.write_tree, Path.rename

    def write_and_die(snapshot, destination, lands_at):
        real_write(snapshot, destination, lands_at)
        raise _Killed

    def rename_and_die(self, destination):
        if self.name == "new":
            raise _Killed
        return real_rename(self, destination)

    with monkeypatch.context() as patch:
        if moment == "writing":
            patch.setattr(approve_module, "write_tree", write_and_die)
        else:
            patch.setattr(Path, "rename", rename_and_die)
        with pytest.raises(_Killed):
            install(
                Snapshot((SkillFile("SKILL.md", b"---\nname: demo\n---\n"),)),
                env.user_skills / "demo",
            )

    assert len(list((env.home / ".claude").rglob("SKILL.md"))) == 2  # something was left
    source = write_skill(env.tmp / "src" / "demo", "demo")
    await import_folder(env.context(), source, ImportRequest(replace=True))
    review = await open_review(env.context(), "demo")
    assert (await approve(env.context(), "demo", review["digest"]))["installed"] is True
