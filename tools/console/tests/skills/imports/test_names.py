"""The names an import can't take: the agent's commands (checked at import and at Approve,
refused while the daemon can't answer), other installed skills (rename or replace), and
names that can't be installed, wherever the name comes from. test_skill_md.py holds what
the files themselves may say."""

import pytest
from fakes.skill_imports import write_skill

from signal_console.agents import DaemonError
from signal_console.skills.imports import (
    ImportRefused,
    ImportRequest,
    NameClash,
    approve,
    import_folder,
    open_review,
)
from signal_console.skills.imports.commands import daemon_command_names

DOWN = DaemonError("the sessions daemon isn't running")


@pytest.mark.parametrize(
    ("stage", "name", "commands", "words", "reimport"),
    [
        ("import", "clear", None, "agent command", False),
        ("import", "reset", None, "agent command", False),  # an alias of /clear
        ("import", "code-review", None, "agent command", False),  # bundled: no catalog row
        ("import", "demo", DOWN, "isn't running", False),
        # A hand-made ~/.claude/skills/clear: a session command's name stays refused.
        ("import", "clear", None, "agent command", True),
        ("approve", "demo", {"demo"}, "agent command", False),  # became a command since
        ("approve", "demo", DOWN, "isn't running", False),
        ("approve", "demo", DOWN, "isn't running", True),  # a re-import still asks the daemon
    ],
)
async def test_command_names_are_refused_at_import_and_approve(
    env, stage, name, commands, words, reimport
):
    context = env.context()
    if reimport:
        write_skill(env.user_skills / name, name)
    source = write_skill(env.tmp / "src" / name, name, **{"notes.md": "new"})
    request = ImportRequest(replace=reimport)
    if stage == "import":
        env.commands = commands or env.commands
        with pytest.raises(ImportRefused, match=words):
            await import_folder(context, source, request)
        assert context.pending.names() == []
        return
    await import_folder(context, source, request)
    digest = (await open_review(context, name))["digest"]
    env.commands = commands

    with pytest.raises(ImportRefused, match=words):
        await approve(context, name, digest)

    assert env.dialogs == []
    assert not (env.user_skills / name / "notes.md").exists()


async def test_daemon_command_names_include_aliases_and_kinds_and_never_start_main():
    class StubDaemon:
        calls: list = []
        main: dict | None = {"id": "main-id", "is_live": True}

        async def call(self, op, args=None):
            self.calls.append((op, args))
            if op == "tree":
                return {"main": self.main, "managers": []}
            rows = [
                {"name": "clear", "kind": "session", "aliases": ["reset", "new"]},
                {"name": "/Review", "kind": "prompt"},
            ]
            return {"agent": "main-id", "commands": rows}

    daemon = StubDaemon()
    names = await daemon_command_names(daemon)

    assert names.every == {"clear", "reset", "new", "review"}
    assert names.session == {"clear", "reset", "new"}
    assert daemon.calls[-1] == ("commands", {"agent": "main-id"})

    # A stopped main is refused in words; the check never restarts it (no ensure_main).
    daemon.main = {"id": "main-id", "is_live": False}
    with pytest.raises(DaemonError, match="main isn't running"):
        await daemon_command_names(daemon)
    assert "ensure_main" not in [op for op, _ in daemon.calls]


@pytest.mark.parametrize(
    ("installed_in", "replace", "can_replace"),
    [
        ("repo", True, False),  # a repo skill's name: rename only, even with replace
        ("user", False, True),  # your own skill: rename or replace
        ("user", True, None),  # replace chosen: the import goes through
        ("pending", False, True),  # already waiting: rename or replace
    ],
)
async def test_a_taken_name_asks_to_rename_or_replace(env, installed_in, replace, can_replace):
    # The fake command list also holds every installed skill's name, as the real CLI's does:
    # that must read as a skill clash (rename or replace), not as an agent command.
    context = env.context()
    folders = {"repo": env.repo / ".claude" / "skills", "user": env.user_skills}
    if installed_in == "pending":
        await import_folder(
            context, write_skill(env.tmp / "first" / "demo", "demo"), ImportRequest()
        )
    else:
        write_skill(folders[installed_in] / "demo", "demo")
    source = write_skill(env.tmp / "src" / "demo", "demo", **{"notes.md": "new"})

    if can_replace is None:
        await import_folder(context, source, ImportRequest(replace=replace))
        review = await open_review(context, "demo")
        assert review["diff"]["added"] == ["notes.md"]  # a re-import shows its diff
        assert (await approve(context, "demo", review["digest"]))["installed"] is True
        assert (env.user_skills / "demo" / "notes.md").read_text() == "new"
        assert [p.name for p in env.user_skills.iterdir()] == ["demo"]
        assert not (env.home / ".claude" / "signal-skill-work").exists()  # no work folders left
        return
    with pytest.raises(NameClash) as caught:
        await import_folder(context, source, ImportRequest(replace=replace))
    assert caught.value.payload()["clash"] == {"name": "demo", "canReplace": can_replace}


# Names with no waiting copy to approve (Windows can't even make a folder called `nul`), or
# that SKILL.md never gives: (folder name, SKILL.md, requested name, words of the refusal).
NAMED_AT_IMPORT = [
    ("demo", "Do it.\n", "demo---x", "starts with a letter"),
    ("demo---x", "Do it.\n", None, "starts with a letter"),
    ("demo", "Do it.\n", "nul", "reserved"),
    ("demo", "---\nname: other\n---\n", "nul", "reserved"),
]


@pytest.mark.parametrize(("folder", "skill_md", "asked", "words"), NAMED_AT_IMPORT)
async def test_a_name_from_outside_skill_md_is_held_to_the_same_rule(
    env, folder, skill_md, asked, words
):
    source = write_skill(env.tmp / "src" / folder, "demo")
    (source / "SKILL.md").write_text(skill_md)

    with pytest.raises(ImportRefused, match=words):
        await import_folder(env.context(), source, ImportRequest(name=asked))

    assert env.context().pending.names() == []


@pytest.mark.parametrize(
    "name", ["demo", "copytone-mine", "s3-sync2", "x", "a" * 64, "nullable", "com10"]
)
async def test_ordinary_names_still_import_and_install(env, name):
    context = env.context()
    await import_folder(context, write_skill(env.tmp / "src" / name, name), ImportRequest())
    digest = (await open_review(context, name))["digest"]

    assert (await approve(context, name, digest))["installed"] is True


# (the name asked for, the name the refusal offers); `clear` is an agent command.
REFUSED_NAMES = [
    ("2fa", "skill-2fa"),
    ("demo--x", "demo-x"),
    ("nul", "skill-nul"),
    ("My_Skill", "my-skill"),
    ("---", "skill"),
    ("a" * 65, "a" * 50),
    ("clear", "clear-2"),
]


@pytest.mark.parametrize(("asked", "offered"), REFUSED_NAMES)
async def test_a_refused_name_offers_one_that_works(env, asked, offered):
    source = write_skill(env.tmp / "src" / "demo", "demo")

    with pytest.raises(NameClash) as caught:
        await import_folder(env.context(), source, ImportRequest(name=asked))

    # A command's name is taken (the page offers `<name>-2`); the rest can't be installed.
    expected = {"name": offered, "canReplace": False, "isTaken": False}
    if asked == "clear":
        expected = {"name": "clear", "canReplace": False}
    assert caught.value.payload()["clash"] == expected
    summary = await import_folder(env.context(), source, ImportRequest(name=offered))
    assert summary["name"] == offered
