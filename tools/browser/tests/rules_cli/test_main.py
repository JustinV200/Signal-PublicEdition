"""The browser-rules CLI: show then apply round trip, and the pattern test box words."""

import json
import subprocess
from dataclasses import replace
from io import StringIO
from pathlib import Path

import pytest
from support.rules_setup import BASE_TOML, NOW, make_files, rules_of

from browser_tool.rules import RulesFiles, rules_to_json
from browser_tool.rules_cli.main import main
from browser_tool.rules_cli.pattern_test import try_pattern


def _run(argv: list[str], files: RulesFiles, capsys, *, stdin: str = "", ask=lambda t, m: True):
    """Run main; returns (exit code, the printed JSON object)."""
    with pytest.raises(SystemExit) as stopped:
        main(argv, ask=ask, files=files, stdin=StringIO(stdin), now=lambda: NOW)
    return stopped.value.code, json.loads(capsys.readouterr().out)


def test_show_then_apply_round_trip(tmp_path: Path, capsys) -> None:
    files = make_files(tmp_path)

    code, shown = _run(["show", "--profile", "desktop"], files, capsys)
    assert code == 0 and shown["editable"] and shown["pending"] == []
    assert shown["allow_secret_fields"] is True and shown["check"]["ok"]

    proposal = replace(rules_of(BASE_TOML), allow=("a.com", "b.com", "new.com"))
    body = json.dumps({"rules": rules_to_json(proposal), "base_hash": shown["base_hash"]})
    asked: list[str] = []
    code, applied = _run(
        ["apply", "--profile", "desktop"],
        files,
        capsys,
        stdin=body,
        ask=lambda title, message: asked.append(message) or True,
    )

    assert code == 0 and applied["asked"] and applied["changed"] and len(asked) == 1
    assert rules_of(files.config_path("desktop").read_text("utf-8")) == proposal
    code, refused = _run(["apply", "--profile", "desktop"], files, capsys, stdin="[1]")
    assert (code, refused["reason"]) == (1, "invalid")


def _hang(*args: object, **kwargs: object) -> None:
    raise subprocess.TimeoutExpired("python", 2.0)


def _never(*args: object, **kwargs: object) -> None:
    raise AssertionError("a child process started for an unsafe pattern")


@pytest.mark.parametrize(
    ("pattern", "text", "run", "expected"),
    [
        (r"\bcancel\b", "Please cancel it", subprocess.run, {"ok": True, "matches": True}),
        (r"\bcancel\b", "go ahead", subprocess.run, {"ok": True, "matches": False}),
        ("(a+)+", "aaaa", _never, "freeze"),
        ("fine", "text", _hang, "took too long"),
        ("fine", "x" * 501, _never, "at most 500"),
    ],
)
def test_pattern_test_words(pattern: str, text: str, run, expected) -> None:
    result = try_pattern(pattern, text, run=run)
    if isinstance(expected, dict):
        assert result == expected
    else:
        assert not result["ok"] and expected in result["words"]
