"""`backup sources --json`, the contract fleet reads."""

import json
import sys
from pathlib import Path

from support.git_repos import make_repo

from signal_backup.cli import main
from signal_backup.parts import part_patterns


def test_sources_json_shape(paths, capsys):
    repo = make_repo(paths.repo_root.parent / "proj")
    extra = paths.home / "extra"
    extra.mkdir()
    paths.settings_file.write_text(f"[sources]\nextra_paths = ['{extra}']\n", encoding="utf-8")

    assert main(["sources", "--json"]) == 0

    document = json.loads(capsys.readouterr().out)
    assert set(document) == {"v", "platform", "pc_id", "parts", "reenter"}
    assert document["v"] == 1 and len(document["pc_id"]) == 16
    parts = {part["id"]: part for part in document["parts"]}
    linux_only = ["signal-keys"] if sys.platform != "win32" else []
    assert list(parts) == [
        *["signal", "claude", "claude-json", "rooms-folders", "vault"],
        *linux_only,
        *["extra:1", "git:proj"],
    ]
    assert set(parts["signal"]) == {"id", "kind", "path", "exists", "exclude", "secret"}
    assert str(paths.repo_root / ".git") in parts["signal"]["exclude"]
    assert parts["claude"]["secret"] and not parts["claude-json"]["exists"]
    assert parts["git:proj"]["kind"] == "git" and parts["git:proj"]["path"] == str(repo)


def test_linked_worktree_is_refused_unless_asked_for(paths, monkeypatch, capsys):
    (paths.repo_root / ".git").write_text("gitdir: elsewhere/worktrees/x", encoding="utf-8")
    assert main(["sources"]) == 0
    monkeypatch.delenv("SIGNAL_BACKUP_REPO_ROOT")
    monkeypatch.setattr(sys.modules["signal_backup.cli.main"], "default_paths", lambda: paths)

    assert main(["sources"]) == 2

    assert "main checkout" in capsys.readouterr().err


def test_sources_json_never_shows_a_lean_rule(paths, capsys):
    """fleet leaves behind what `exclude` names, so only the fixed patterns may be in it."""
    chat = paths.home / ".claude" / "projects" / "p" / "a.jsonl"
    chat.parent.mkdir(parents=True)
    chat.write_text("{}", encoding="utf-8")
    paths.settings_file.write_text("[keep]\nchats_days = 0\n", encoding="utf-8")

    assert main(["sources", "--json"]) == 0

    for part in json.loads(capsys.readouterr().out)["parts"]:
        fixed = part_patterns(part["id"], Path(part["path"]))
        assert part["exclude"] == [line for line in fixed if not line.startswith("!")]
