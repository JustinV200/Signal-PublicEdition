"""Tool skills: `setup wire` copies a tool's skill into the user's skills folder (a temp one:
conftest's user_skills patches it), keeps what the user made or changed, and says in
`setup status` when the copy is missing or old."""

import json
import shutil
from pathlib import Path

import pytest

from signal_setup import health, progress, registry, wiring
from signal_setup.cli import agent
from signal_setup.wiring import ledger
from tests.conftest import REPO, write_tool_skill

SKILL = "whiteboard-design"


def _set_up_whiteboard(root: Path) -> None:
    """Record whiteboard's required steps done, so wire adds it."""
    data = progress.load(root)
    for step in registry.by_id("whiteboard").steps:
        if not step.optional:
            progress.set_step(data, "whiteboard", step.id, progress.DONE)
    progress.save(root, data)


def _skip_whiteboard(root: Path) -> None:
    data = progress.load(root)
    progress.set_skipped(data, "whiteboard")
    progress.save(root, data)


def _wire(root: Path, capsys) -> list[str]:
    """Run `setup wire --yes` and return the notes it printed."""
    assert agent.wire(root, True) == 0
    return json.loads(capsys.readouterr().out)["notes"]


def test_wire_installs_the_tool_skill_and_dropping_the_tool_takes_it_out(
    tmp_path: Path, machine, by_hand, user_skills, capsys
) -> None:
    write_tool_skill(tmp_path)
    _set_up_whiteboard(tmp_path)

    agent.plan(tmp_path)
    out = capsys.readouterr().out
    assert f"{SKILL} skill to your own skills folder" in out
    assert f"Skills (~/.claude/skills): {SKILL}" in out

    _wire(tmp_path, capsys)
    assert (user_skills / SKILL / "ref" / "notes.md").read_text("utf-8") == "n"
    assert set(ledger.load(tmp_path).skills) == {SKILL}

    _skip_whiteboard(tmp_path)
    _wire(tmp_path, capsys)
    assert not (user_skills / SKILL).exists()
    assert ledger.load(tmp_path).skills == {}


@pytest.mark.parametrize("when", ["before", "after"])
def test_wire_leaves_a_skill_the_user_made_or_changed(
    tmp_path: Path, machine, by_hand, user_skills, capsys, when: str
) -> None:
    write_tool_skill(tmp_path)
    _set_up_whiteboard(tmp_path)
    mine = "mine\n"
    if when == "before":
        (user_skills / SKILL).mkdir(parents=True)
        (user_skills / SKILL / "SKILL.md").write_text(mine, "utf-8")
    notes = _wire(tmp_path, capsys)
    if when == "after":
        (user_skills / SKILL / "SKILL.md").write_text(mine, "utf-8")

    _skip_whiteboard(tmp_path)
    notes += _wire(tmp_path, capsys)

    assert (user_skills / SKILL / "SKILL.md").read_text("utf-8") == mine
    assert ledger.load(tmp_path).skills == {}
    assert any(SKILL in note for note in notes)


def test_status_hint_follows_the_copy_and_wire_refreshes_it(
    tmp_path: Path, machine, by_hand, user_skills, capsys
) -> None:
    source = write_tool_skill(tmp_path)
    _set_up_whiteboard(tmp_path)
    tool = registry.by_id("whiteboard")
    _wire(tmp_path, capsys)
    assert wiring.skill_hint(tmp_path, tool, user_skills) is None

    (source / "SKILL.md").write_text("v2\n", "utf-8")
    assert "out of date" in wiring.skill_hint(tmp_path, tool, user_skills)

    _wire(tmp_path, capsys)
    assert (user_skills / SKILL / "SKILL.md").read_text("utf-8") == "v2\n"
    assert wiring.skill_hint(tmp_path, tool, user_skills) is None

    shutil.rmtree(user_skills / SKILL)
    row = health.health_rows(tmp_path, only=frozenset({"whiteboard"}))[0]
    assert "not installed" in row["skill_hint"]


def test_every_tool_skill_ships_with_its_tool() -> None:
    for tool in registry.load():
        for name in tool.skills:
            skill_file = REPO / registry.skill_source(tool.id, name) / "SKILL.md"
            assert f"name: {name}" in skill_file.read_text("utf-8").splitlines()


@pytest.mark.parametrize(
    "name", ["../evil", "a/b", "a\\b", "Bad", "", "x" * 65, ".hidden", "..", None]
)
def test_a_bad_skill_name_is_refused(name) -> None:
    with pytest.raises(ValueError, match="bad skill name"):
        registry.check_skill_name("whiteboard", name)
    registry.check_skill_name("whiteboard", SKILL)  # a good name passes
