"""The skills catalog: the sanitizing table, name and clash marks, and the three sources."""

import json
import os
import subprocess
from pathlib import Path

import pytest

from signal_console.skills.catalog import SkillSource, default_sources, list_skills
from signal_console.skills.catalog.frontmatter import (
    clean_description,
    parse_frontmatter,
    skill_summary,
)
from signal_console.skills.catalog.names import mark_names


@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"summary": "Does a thing.", "description": "Long. More."}, ("Does a thing.", False)),
        ({"description": "First bit here. Second bit."}, ("First bit here.", True)),
        # No split inside "1.2": a stop needs whitespace (or the end) after it.
        (
            {"description": "Version 1.2 is fine and has no stop"},
            ("Version 1.2 is fine and has no stop", True),
        ),
        ({}, ("", False)),
    ],
)
def test_skill_summary(fields, expected):
    assert skill_summary(fields) == expected


def test_long_summary_is_cut_at_a_word_end():
    summary, from_description = skill_summary({"summary": "word " * 40})
    assert summary.endswith("word...")
    assert len(summary) <= 120
    assert not from_description


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # A stray or unclosed "<" loses only itself, never the text after it.
        ("x < 5 and y > 2", "x 5 and y 2"),
        ("a <b and more text", "a b and more text"),
        ("<script>alert(1)</script>do <b>it</b>", None),
        ("line one\nline two\r\n\tline three", "line one line two line three"),
        ("ok \u202e\u2066reversed\u200b\x00\x1b[31m", None),
        ("x" * 5000, None),
        ("**bold** `code` # head > quote", None),
    ],
)
def test_hostile_description_becomes_one_safe_short_line(raw, expected):
    cleaned = clean_description(raw)
    assert len(cleaned) <= 200
    assert all(ch not in cleaned for ch in "<>\n\r\t\x00\x1b\u202e\u2066\u200b*`#")
    if expected is not None:
        assert cleaned == expected


@pytest.mark.parametrize(
    ("name", "valid"),
    [("", False), ("a" * 64, True), ("a" * 65, False), ("Bad_Name", False), ("ok-1", True)],
)
def test_name_shape_boundaries(name, valid):
    rows = [{"name": name}]
    mark_names(rows)
    assert rows[0]["valid"] is valid


@pytest.mark.parametrize(
    "name", ["a<b>", "<i>clear</i>", "alpha\x00", "al\u202epha", "al\u200bpha"]
)
def test_names_with_markup_or_hidden_characters_are_invalid(tmp_path, name):
    # Checked as written, though the cleaned text would look valid ("clear", "alpha").
    _skill(tmp_path, "s", f"---\nname: {name}\ndescription: d\n---\n")

    (row,) = list_skills([SkillSource("user", tmp_path)], ["clear"])

    assert row["valid"] is False
    assert "raw_name" not in row


def test_folded_frontmatter_is_joined():
    text = "---\nname: a\ndescription: >\n  first\n  second\n---\nbody"
    assert parse_frontmatter(text) == {"name": "a", "description": "first second"}


def _skill(root: Path, folder: str, text: str) -> None:
    (root / folder).mkdir(parents=True)
    (root / folder / "SKILL.md").write_text(text, encoding="utf-8")


def test_lists_all_three_sources_with_names_and_clashes(tmp_path):
    repo, home = tmp_path / "repo", tmp_path / "home"
    _skill(repo / ".claude" / "skills", "alpha", "---\nname: alpha\ndescription: repo one\n---\n")
    _skill(repo / ".claude" / "skills", "Bad_Name", "---\nname: Bad_Name\ndescription: d\n---\n")
    _skill(home / ".claude" / "skills", "alpha", "---\nname: alpha\ndescription: user one\n---\n")
    _skill(home / ".claude" / "skills", "clear", "---\nname: clear\ndescription: c\n---\n")
    plugin = tmp_path / "plug"
    _skill(plugin / "skills", "beta", "---\ndescription: plugin one\n---\n")
    off = tmp_path / "off"
    _skill(off / "skills", "gamma", "---\ndescription: disabled\n---\n")
    index = home / ".claude" / "plugins"
    index.mkdir(parents=True)
    # "p@m" is a single install (a dict, not a list); "off@m" is disabled in settings.json.
    plugins = {
        "p@m": {"installPath": str(plugin)},
        "off@m": [{"installPath": str(off)}],
    }
    (index / "installed_plugins.json").write_text(json.dumps({"plugins": plugins}))
    settings = {"enabledPlugins": {"off@m": False}}
    (home / ".claude" / "settings.json").write_text(json.dumps(settings))

    listed = list_skills(default_sources(repo, home), ["/clear"])
    rows = {(r["source"], r["name"]): r for r in listed}

    assert set(rows) == {
        ("repo", "alpha"),
        ("repo", "Bad_Name"),
        ("user", "alpha"),
        ("user", "clear"),
        ("plugin p@m", "beta"),
    }
    assert not rows[("repo", "alpha")]["unique"]
    assert "share" in rows[("repo", "alpha")]["problem"]
    assert rows[("repo", "Bad_Name")]["valid"] is False
    assert rows[("user", "clear")]["unique"] is False
    assert "command" in rows[("user", "clear")]["problem"]
    beta = rows[("plugin p@m", "beta")]
    assert (beta["valid"], beta["unique"], beta["description"]) == (True, True, "plugin one")


def _link(target: Path, link: Path, kind: str) -> bool:
    """Make a symlink or a junction at `link`; False when this machine can't."""
    try:
        if kind == "symlink":
            link.symlink_to(target, target_is_directory=True)
        else:
            cmd = ["cmd", "/c", "mklink", "/J", str(link), str(target)]
            subprocess.run(cmd, check=True, capture_output=True)
    except (OSError, subprocess.SubprocessError):
        return False
    return True


@pytest.mark.parametrize("hostile", ["symlink", "junction", "late-frontmatter"])
def test_source_security_rows_are_skipped_or_cut(tmp_path, hostile):
    root = tmp_path / "skills"
    _skill(root, "plain", "---\nname: plain\ndescription: d\n---\n")
    expected = {"plain": "d"}
    if hostile == "late-frontmatter":
        # The description sits past the 64 KB read cap, so it is never read.
        _skill(root, "big", "---\nname: big\nfiller: " + "x" * 70000 + "\ndescription: late\n---\n")
        expected["big"] = ""
    else:
        if hostile == "junction" and os.name != "nt":
            pytest.skip("junctions are Windows only")
        real = tmp_path / "elsewhere"
        _skill(real, "real", "---\nname: real\ndescription: d\n---\n")
        if not _link(real / "real", root / "linked", hostile):
            pytest.skip(f"can't create a {hostile} here")

    rows = {r["name"]: r["description"] for r in list_skills([SkillSource("user", root)])}

    assert rows == expected
