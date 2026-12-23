import os

from claude_sessions.agents.codex.home import CONFIG_TEXT, clean_home, codex_home


def test_config_replaced_whole(tmp_path):
    home = codex_home(tmp_path)
    clean_home(home)
    config = home / "config.toml"
    assert config.read_text(encoding="utf-8") == CONFIG_TEXT
    first = config.stat().st_ino
    clean_home(home)
    assert config.stat().st_ino == first  # Unchanged content isn't rewritten.
    config.write_text(CONFIG_TEXT + '[projects."/x"]\ntrust_level = "trusted"\n', encoding="utf-8")
    clean_home(home)
    assert config.read_text(encoding="utf-8") == CONFIG_TEXT
    assert sorted(p.name for p in home.iterdir()) == ["config.toml"]
    if os.name != "nt":
        assert home.stat().st_mode & 0o777 == 0o700


def test_planted_rules_removed(tmp_path):
    home = codex_home(tmp_path)
    (home / "rules").mkdir(parents=True)
    (home / "rules" / "default.rules").write_text("allow", encoding="utf-8")
    (home / "prompts").mkdir()
    for name in ("AGENTS.md", "AGENTS.override.md", "hooks.json", ".env"):
        (home / name).write_text("planted", encoding="utf-8")
    clean_home(home)
    assert sorted(p.name for p in home.iterdir()) == ["config.toml"]


def test_auth_file_untouched(tmp_path):
    home = codex_home(tmp_path)
    (home / "sessions").mkdir(parents=True)
    (home / "sessions" / "rollout.jsonl").write_text("{}", encoding="utf-8")
    auth = home / "auth.json"
    auth.write_text('{"made": "up"}', encoding="utf-8")
    before = auth.stat().st_mtime_ns
    clean_home(home)
    assert auth.read_text(encoding="utf-8") == '{"made": "up"}'
    assert auth.stat().st_mtime_ns == before
    assert (home / "sessions" / "rollout.jsonl").exists()
