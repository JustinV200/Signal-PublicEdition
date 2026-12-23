"""Security table: a folder import refuses links, hardlinks and anything over the caps."""

import errno
import json
import os
from pathlib import Path

import pytest
from fakes.skill_imports import write_skill

from signal_console.server.routes.skills.common import refusing
from signal_console.skills.imports import (
    ImportRefused,
    ImportRequest,
    discard,
    import_folder,
    import_git,
)
from signal_console.skills.imports import snapshot as snapshot_module


def _symlink_file(skill: Path, outside: Path) -> None:
    os.symlink(outside / "secret.txt", skill / "notes.md")


def _symlink_folder(skill: Path, outside: Path) -> None:
    os.symlink(outside, skill / "docs", target_is_directory=True)


def _junction(skill: Path, outside: Path) -> None:
    if os.name != "nt":
        pytest.skip("junctions are Windows only")
    import _winapi

    _winapi.CreateJunction(str(outside), str(skill / "docs"))


def _hardlink(skill: Path, outside: Path) -> None:
    os.link(outside / "secret.txt", skill / "notes.md")


def _too_big(skill: Path, outside: Path) -> None:
    (skill / "big.bin").write_bytes(b"x" * 2048)


def _too_many(skill: Path, outside: Path) -> None:
    for index in range(4):
        (skill / f"f{index}.md").write_text("x")


def _too_many_folders(skill: Path, outside: Path) -> None:
    (skill / "a" / "a" / "a" / "a" / "a").mkdir(parents=True)


def _unreadable_name(skill: Path, outside: Path) -> None:
    # A name that isn't valid text: NTFS takes a lone surrogate; Linux takes any byte, which
    # Python reads back as one.
    name = "a\ud800.md" if os.name == "nt" else os.fsdecode(b"a\xff.md")
    (skill / name).write_text("x")


@pytest.mark.parametrize(
    ("make", "words"),
    [
        (_unreadable_name, "isn't valid text"),
        (_symlink_file, "link"),
        (_symlink_folder, "link"),
        (_junction, "link"),
        (_hardlink, "Hardlinks"),
        (_too_big, "at most"),
        (_too_many, "at most"),
        (_too_many_folders, "at most"),  # empty folders count toward the cap too
    ],
)
async def test_folder_import_refuses_links_and_caps(env, monkeypatch, make, words):
    monkeypatch.setattr(snapshot_module, "MAX_TOTAL_BYTES", 1024)
    monkeypatch.setattr(snapshot_module, "MAX_FILE_COUNT", 4)
    outside = env.tmp / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("the owner's file")
    skill = write_skill(env.tmp / "src" / "demo", "demo")
    try:
        make(skill, outside)
    except OSError as error:  # symlinks need Developer Mode or admin on Windows
        pytest.skip(f"can't make the link here: {error}")

    with pytest.raises(ImportRefused, match=words):
        await import_folder(env.context(), skill, ImportRequest())

    assert env.context().pending.names() == []


async def test_folder_import_refuses_a_linked_root(env):
    real = write_skill(env.tmp / "real", "demo")
    link = env.tmp / "link"
    if os.name == "nt":  # a junction needs no privilege; a symlink does
        import _winapi

        _winapi.CreateJunction(str(real), str(link))
    else:
        os.symlink(real, link, target_is_directory=True)

    with pytest.raises(ImportRefused, match="plain folder"):
        await import_folder(env.context(), link, ImportRequest())


@pytest.mark.skipif(os.name != "nt", reason="UNC paths are Windows only")
async def test_folder_import_refuses_a_network_path(env):
    with pytest.raises(ImportRefused, match="Network"):
        await import_folder(env.context(), Path(r"\\attacker\share\demo"), ImportRequest())


@pytest.mark.skipif(os.name != "nt", reason="junctions are Windows only")
async def test_discard_refuses_a_planted_link_and_leaves_its_target(env):
    import _winapi

    target = env.tmp / "owner"
    (target / "keep.txt").parent.mkdir()
    (target / "keep.txt").write_text("mine")
    (env.tmp / "pending").mkdir()
    _winapi.CreateJunction(str(target), str(env.tmp / "pending" / "demo"))

    with pytest.raises(ImportRefused, match="link"):
        await discard(env.context(), "demo")

    assert (target / "keep.txt").read_text() == "mine"


# Text a hostile author or the system might try to get onto the page.
SECRET = "sec\u202e\u00a0ret"
GIT_URL = "https://example.com/demo.git"


async def _link_name(env):
    env.git_reply["ls"] = f"120000 bbb 0\t{SECRET}\0"
    await import_git(env.context(), GIT_URL, ImportRequest())


async def _frontmatter_line(env):
    source = write_skill(env.tmp / "src" / "demo", "demo")
    (source / "SKILL.md").write_text(f"---\n{SECRET}\n---\n", encoding="utf-8")
    await import_folder(env.context(), source, ImportRequest())


async def _failed_clone(env):
    env.git_reply["error"] = f"fatal: {SECRET}: Repository not found"
    await import_git(env.context(), GIT_URL, ImportRequest())


async def _disk_error(env):
    raise OSError(errno.EACCES, SECRET, SECRET)


@pytest.mark.parametrize(
    ("fail", "words"),
    [
        (_link_name, '"sec<U+202E><U+00A0>ret"'),
        (_frontmatter_line, "Line 2 of SKILL.md"),
        (_failed_clone, "it isn't public"),
        (_disk_error, "you don't have access"),
    ],
)
async def test_a_refusal_never_carries_the_authors_or_the_systems_words(env, fail, words):
    async def handler(request):
        await fail(env)

    response = await refusing(handler)(None)

    error = json.loads(response.text)["error"]
    assert (response.status, words in error) == (409, True), error
    assert not {"\u202e", "\u00a0"} & set(error)
    assert fail is _link_name or "sec" not in error
