"""Shared setup for the rules writer and CLI tests: a config file plus its record in tmp_path."""

import tomllib
from datetime import UTC, datetime
from pathlib import Path

from browser_tool.config import settings_from_dict
from browser_tool.rules import Rules, RulesFiles, rules_from_settings, write_record

NOW = datetime(2026, 12, 16, tzinfo=UTC)
BASE_TOML = """\
[browser]
headless = false  # watch it

[policy]
allow = ["a.com", "b.com"]  # sites
deny = ["bad.com"]
allow_all = false

[gates]
always_confirm = ["purchase", "send"]
patterns = ['\\bcancel\\b']
confirm_timeout_s = 120
no_confirm_origins = ["https://chat.example.com"]
allow_secret_fields = true  # job accounts only

[duo]
voice_heads_up = true
"""


def rules_of(text: str) -> Rules:
    """The canonical Rules a config text holds."""
    return rules_from_settings(settings_from_dict(tomllib.loads(text)))


def make_files(
    tmp_path: Path, text: str = BASE_TOML, profile: str = "desktop", record: bool = True
) -> RulesFiles:
    """Write `text` as the profile's config file (and, unless `record` is False, its record)."""
    files = RulesFiles(tmp_path)
    files.config_path(profile).write_text(text, encoding="utf-8")
    if record:
        write_record(profile, rules_of(text), "first start", NOW, files)
    return files
