"""What SKILL.md and a skill's files may say: frontmatter another reader could name
differently, a `name:` line that says more than the name, and folders that would load as
more than the one skill, all refused at import and again at Approve."""

import pytest
from fakes.skill_imports import write_skill

from signal_console.skills.imports import (
    ImportRefused,
    ImportRequest,
    approve,
    import_folder,
    open_review,
)
from signal_console.skills.imports.snapshot import read_tree


async def test_a_rename_rewrites_the_skill_name(env):
    write_skill(env.repo / ".claude" / "skills" / "demo", "demo")
    source = write_skill(env.tmp / "src" / "demo", "demo")
    (source / "SKILL.md").write_text("---\nname: demo\n---\nname: body text\n")

    summary = await import_folder(env.context(), source, ImportRequest(name="demo-two"))

    review = await open_review(env.context(), "demo-two")
    skill_md = next(f for f in review["files"] if f["path"] == "SKILL.md")
    assert summary["name"] == "demo-two"
    assert skill_md["text"].splitlines() == ["---", "name: demo-two", "---", "name: body text"]


# Frontmatter a YAML reader (the CLI) could name `clear` while our reader sees `demo` or nothing.
@pytest.mark.parametrize(
    "frontmatter",
    [
        "---\n name: clear\n description: x\n---",  # an indented block
        '---\n"name": clear\n---',  # a quoted key
        '---\n"n\\x61me": clear\n---',  # a quoted key with an escape
        "---\nname : clear\n---",  # a space before the colon
        "---\nname: clear\nname: demo\n---",  # two keys, the declared one last
        "---\nName: clear\n---",  # another spelling
        "---\n{name: clear}\n---",  # a flow mapping
        "--- {name: clear}\n---",  # a flow mapping on the opening line
        "---\nx: &a\n  name: clear\n<<: *a\n---",  # a merge key
        "---\n? name\n: clear\n---",  # an explicit key
        "---\n!!str name: clear\n---",  # a tag
        "---\ndescription: x\n ---\nname: clear\n---",  # an indented fence
        "---\ndescription: x name: clear\n---",  # a line break only one reader sees
        "\n---\nname: clear\n---",  # a block after a blank line
    ],
)
async def test_frontmatter_a_yaml_reader_could_name_differently_is_refused(env, frontmatter):
    source = write_skill(env.tmp / "src" / "demo", "demo")
    (source / "SKILL.md").write_text(frontmatter + "\nDo it.\n", encoding="utf-8")

    with pytest.raises(ImportRefused, match="SKILL.md"):
        await import_folder(env.context(), source, ImportRequest())

    assert env.context().pending.names() == []


async def test_approve_checks_the_frontmatter_again(env):
    context = env.context()
    await import_folder(context, write_skill(env.tmp / "src" / "demo", "demo"), ImportRequest())
    await open_review(context, "demo")
    # A quarantine file changed after the import, with the reviewed hash brought up to match.
    skill_md = context.pending.root / "demo" / "skill" / "SKILL.md"
    skill_md.write_text("---\nname: a\nname: b\n---\n")
    digest = (await open_review(context, "demo"))["digest"]

    with pytest.raises(ImportRefused, match="more than one"):
        await approve(context, "demo", digest)

    assert env.dialogs == []


# (name, file added to the skill, SKILL.md lines after `name:`, words of the refusal)
MORE_THAN_A_SKILL = [
    ("demo", ".claude-plugin/plugin.json", "", "more than a skill"),
    ("demo", ".Claude-Plugin/plugin.json", "", "more than a skill"),
    ("demo", "sub/.claude-plugin/plugin.json", "", "more than a skill"),
    ("demo", ".claude/skills/inner/SKILL.md", "", "more than a skill"),
    ("synced", None, "", "reserved"),
    ("anthropic-skills", None, "", "reserved"),
    ("true", None, "", "reserved"),
    # A name with `---` is refused by the name rule, or first by the line that holds it.
    ("demo---x", None, "", "---|starts with a letter"),
    ("demo--x", None, "", "starts with a letter"),
    ("0x10", None, "", "starts with a letter"),
    ("1e3", None, "", "starts with a letter"),
    ("010", None, "", "starts with a letter"),
    ("demo", None, "  words\n", "one line"),
    ("demo", None, "- words\n", "one line"),
    ("demo", None, "description: a --- b\n", "`---` inside"),
    ("demo", None, "description: a\0b\n", "no NUL bytes"),
]


@pytest.mark.parametrize("stage", ["import", "approve"])
@pytest.mark.parametrize(("name", "extra", "continued", "words"), MORE_THAN_A_SKILL)
async def test_more_than_a_skill_is_refused_at_import_and_approve(
    env, stage, name, extra, continued, words
):
    context = env.context()
    synced = env.user_skills / "synced" / "pdf" / "SKILL.md"
    if name == "synced":
        synced.parent.mkdir(parents=True)
        synced.write_text("from claude.ai")
    source = write_skill(env.tmp / "src" / name, name, **({extra: "{}"} if extra else {}))
    # At import SKILL.md says another name, so the rename runs before the check.
    said = "other" if stage == "import" else name
    (source / "SKILL.md").write_text(f"---\nname: {said}\n{continued}---\nDo it.\n")

    if stage == "import":
        with pytest.raises(ImportRefused, match=words):
            await import_folder(context, source, ImportRequest(name=name))
        assert context.pending.names() == []
    else:
        # Put past the import's check, as an import already waiting would be.
        context.pending.save(name, read_tree(source), "folder x")
        digest = (await open_review(context, name))["digest"]
        with pytest.raises(ImportRefused, match=words):
            await approve(context, name, digest)

    assert env.dialogs == []
    assert not (env.user_skills / name / "SKILL.md").exists()
    if name == "synced":
        assert synced.read_text() == "from claude.ai"


async def test_ordinary_repo_files_still_import(env):
    files = {".gitignore": "x", ".github/workflows/ci.yml": "x", "CLAUDE.md": "x"}
    source = write_skill(env.tmp / "src" / "demo", "demo", **files)

    summary = await import_folder(env.context(), source, ImportRequest())

    assert summary["fileCount"] == len(files) + 1


# Frontmatter whose `name:` our parser cleans to "demo" (or nothing) while Claude Code reads more.
SAYS_MORE = [
    'name: demo"',
    "name: \"'demo'\"",
    'name: "\'"',
    "name: '\"demo\"'",
    "name: demo\n  \u3000",
    "name: demo\n\n  words",
    "name:\n\n  other",
    "name:\n# note\n  other",
]


@pytest.mark.parametrize("stage", ["import", "approve"])
@pytest.mark.parametrize("lines", SAYS_MORE)
async def test_a_name_line_that_says_more_than_the_name_is_refused(env, stage, lines):
    context = env.context()
    source = write_skill(env.tmp / "src" / "demo", "demo")
    (source / "SKILL.md").write_text(f"---\n{lines}\n---\nDo it.\n", encoding="utf-8")

    if stage == "import":
        with pytest.raises(ImportRefused, match="one line"):
            await import_folder(context, source, ImportRequest(name="demo"))
        assert context.pending.names() == []
    else:
        context.pending.save("demo", read_tree(source), "folder x")
        digest = (await open_review(context, "demo"))["digest"]
        with pytest.raises(ImportRefused, match="one line"):
            await approve(context, "demo", digest)

    assert env.dialogs == []
    assert not (env.user_skills / "demo").exists()


@pytest.mark.parametrize(
    "skill_md",
    [
        "---\nname: demo\n---\n",
        "---\nname: 'demo'\n---\n",
        '---\nname: "demo"\n---\n',
        "---\nname: demo \t \n---\n",
        "---\r\nname: demo\r\ndescription: x\r\n---\r\n",
        "---\nname: demo\n\ndescription: x\n---\n",
        "---\nname:\ndescription: x\n---\n",
        "---\ndescription: x\n---\n",
        "Do it.\n",
    ],
)
async def test_an_honest_name_line_imports_and_installs(env, skill_md):
    context = env.context()
    source = write_skill(env.tmp / "src" / "demo", "demo")
    (source / "SKILL.md").write_bytes(skill_md.encode())

    await import_folder(context, source, ImportRequest())
    digest = (await open_review(context, "demo"))["digest"]

    assert (await approve(context, "demo", digest))["installed"] is True
