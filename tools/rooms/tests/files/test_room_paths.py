"""Path rules: what may sync, key folding, and safe paths that refuse links."""

import pytest
from fakes.files_room import make_dir_link

from signal_rooms.files import FilePathError, check_rel_path, path_key, safe_room_path

REFUSED = [
    "../x", "a/../../x", "/etc/passwd",
    "C:/x", "C:x", "a.txt:Zone.Identifier", "a\\b", "a<b",
    "CON", "con.txt", "sub/NUL.md", "COM1", "lpt¹.x",
    ".git/config", "x/.GIT/hooks/pre-commit", ".claude/settings.json", "deep/a/.Claude/x",
    ".mcp.json", "sub/.MCP.json", "CLAUDE.md", "docs/claude.md", "CLAUDE.local.md",
    "log/abc.json", "LOG/x", "intents/a.log", "chat.md", "Agent.md", "room.json",
    "Source-of-Truth.md",
    "a/./b", "a//b", "", "a/",
    "trailing.", "trailing ", " lead.txt", "sub/ x",
    "PROGRA~1/x", "CLAUDE~1.MD",
    "x.tmp", "~$doc.docx", ".signal-part-ab",
    "a\x00b", "a\u202eb",
    "a" * 401, "/".join(["d"] * 33), "ß" * 128,
    "e\u0301.txt",
    5, None,
]  # fmt: skip
ALLOWED = ["notes.md", "sub/chat.md", "skills/x/SKILL.md", "shared/ab12/build.log", "Café.txt",
           "log.txt", "catalog/x", "ß" * 127]  # fmt: skip


@pytest.mark.parametrize("rel", REFUSED)
def test_refused_paths(rel):
    with pytest.raises(FilePathError):
        check_rel_path(rel)


@pytest.mark.parametrize("rel", ALLOWED)
def test_allowed_paths(rel):
    assert check_rel_path(rel) == rel


def test_path_key_folds_case():
    assert path_key("A/B.txt") == path_key("a/b.TXT")


def test_safe_room_path_refuses_links(tmp_path):
    room, outside = tmp_path / "room", tmp_path / "outside"
    (room / "sub").mkdir(parents=True)
    outside.mkdir()
    assert safe_room_path(room, "sub/x.txt") == room / "sub" / "x.txt"
    make_dir_link(outside, room / "link")
    with pytest.raises(FilePathError):
        safe_room_path(room, "link/x.txt")
