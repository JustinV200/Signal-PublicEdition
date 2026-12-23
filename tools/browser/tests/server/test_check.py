"""`browser-tool --check`: passes only a config the server could start with."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from browser_tool.rules import STRICT_RULES, RulesFiles, rules_to_json
from browser_tool.server.check import EXIT_CONFIG_ERROR, EXIT_OK, check_summary


@pytest.mark.parametrize(
    ("toml", "code", "words_start"),
    [
        ('[policy]\nallow = ["github.com", "*.example.org"]\n', EXIT_OK, "config OK, 2 sites"),
        ("[policy]\nallow = []\n", EXIT_OK, "config OK, but no site"),
        ("[nope]\nx = 1\n", EXIT_CONFIG_ERROR, "config problem:"),
        # Regression: loaded fine, but the server refuses the pattern at start.
        ('[policy]\nallow = ["https://github.com/x"]\n', EXIT_CONFIG_ERROR, "config problem:"),
        ('[duo]\ncode_relay_sites = ["a b"]\n', EXIT_CONFIG_ERROR, "config problem: [duo]"),
    ],
)
def test_check_summary(tmp_path: Path, toml: str, code: int, words_start: str) -> None:
    config = tmp_path / "browser.toml"
    config.write_text(toml, encoding="utf-8")

    exit_code, summary = check_summary(config)

    assert (exit_code, summary["words"][: len(words_start)]) == (code, words_start)


def test_check_summary_says_a_looser_file_waits_and_an_unreadable_record_is_strict(
    tmp_path: Path,
) -> None:
    files = RulesFiles(tmp_path)
    config = files.config_path("desktop")
    config.write_text('[policy]\nallow = ["a.com", "b.com"]\n', encoding="utf-8")
    record = files.record_path("desktop")
    record.parent.mkdir(parents=True)

    stored = replace(STRICT_RULES, allow=("a.com",))
    record.write_text(json.dumps({"version": 1, "rules": rules_to_json(stored)}), encoding="utf-8")
    _, pending = check_summary(config, files)
    record.write_text("{broken", encoding="utf-8")
    _, unreadable = check_summary(config, files)

    assert pending["words"] == "config OK, 1 site allowed; file changes wait for your Allow"
    assert pending["fix"].startswith("Open the Browser page")
    assert unreadable["words"].startswith("config OK, but the allowed-rules record can't be read")
