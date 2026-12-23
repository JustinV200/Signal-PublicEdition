"""apply_rules: nothing loosening is written without the owner's Allow; Deny writes nothing."""

import tomllib
from dataclasses import replace
from pathlib import Path

import pytest
from support.rules_setup import BASE_TOML, NOW, make_files, rules_of

from browser_tool.config import TOOL_ROOT, Settings
from browser_tool.rules import (
    RulesFiles,
    change_words,
    diff_rules,
    read_record,
    rules_from_settings,
    rules_hash,
    rules_to_json,
)
from browser_tool.rules.writer import ApplyRequest, ApplyResult, apply_rules

BASE = rules_of(BASE_TOML)


class FakeAsk:
    """Records every dialog and answers a fixed Allow or Deny."""

    def __init__(self, answer: bool) -> None:
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    def __call__(self, title: str, message: str) -> bool:
        self.calls.append((title, message))
        return self.answer


def _apply(files: RulesFiles, proposal, ask, *, base_hash=None, profile="desktop") -> ApplyResult:
    if base_hash is None:
        base_hash = rules_hash(BASE)
    request = ApplyRequest(profile, rules_to_json(proposal), base_hash)
    return apply_rules(request, ask, files, lambda: NOW)


def _bytes(files: RulesFiles) -> tuple[bytes, bytes]:
    return files.config_path("desktop").read_bytes(), files.record_path("desktop").read_bytes()


LOOSER = {
    "add an allowed site": {"allow": ("a.com", "b.com", "c.com")},
    "switch to all sites": {"allow_all": True},
    "turn send off": {"always_confirm": ("purchase",)},
    "remove a pattern": {"patterns": ()},
    "add a trusted origin": {"no_confirm_origins": ("https://chat.example.com", "https://x.com")},
    "remove a blocked site": {"deny": ()},
    "mixed save": {"deny": ("bad.com", "x.com"), "allow": ("a.com", "b.com", "c.com")},
}


@pytest.mark.parametrize("answer", [False, True], ids=["deny", "allow"])
@pytest.mark.parametrize("change", list(LOOSER.values()), ids=list(LOOSER))
def test_loosening_needs_the_dialogs_allow(tmp_path: Path, change: dict, answer: bool) -> None:
    files, ask = make_files(tmp_path), FakeAsk(answer)
    proposal = replace(BASE, **change)
    before = _bytes(files)

    result = _apply(files, proposal, ask)

    assert len(ask.calls) == 1
    shown = ask.calls[0][1]
    assert all(change_words(c) in shown for c in diff_rules(BASE, proposal))
    if not answer:
        assert (result.ok, result.reason) == (False, "denied")
        assert _bytes(files) == before
        return
    assert result.ok and result.asked
    assert rules_of(files.config_path("desktop").read_text("utf-8")) == proposal
    assert read_record("desktop", files) == proposal


STRICTER = {
    "add a blocked site": ({}, {"deny": ("bad.com", "x.com")}),
    "add a gate": ({}, {"always_confirm": ("purchase", "send", "delete")}),
    "add a pattern": ({}, {"patterns": ("\\bcancel\\b", "pay")}),
    "remove an allowed site": ({}, {"allow": ("a.com",)}),
    "switch to only sites": ({"allow_all": True}, {"allow_all": False}),
    "remove an origin": ({}, {"no_confirm_origins": ()}),
    "change the timeout": ({}, {"confirm_timeout_s": 60}),
}


@pytest.mark.parametrize(("base", "change"), list(STRICTER.values()), ids=list(STRICTER))
def test_stricter_saves_apply_without_asking(tmp_path: Path, base: dict, change: dict) -> None:
    start = replace(BASE, **base)
    files = make_files(
        tmp_path,
        BASE_TOML.replace("allow_all = false", f"allow_all = {str(start.allow_all).lower()}"),
    )
    ask, proposal = FakeAsk(True), replace(start, **change)

    result = _apply(files, proposal, ask, base_hash=rules_hash(start))

    assert result.ok and not result.asked and ask.calls == []
    assert rules_of(files.config_path("desktop").read_text("utf-8")) == proposal
    assert read_record("desktop", files) == proposal
    assert '"how": "stricter"' in files.record_path("desktop").read_text("utf-8")


@pytest.mark.parametrize("flip_to", [True, False])
def test_mode_switch_writes_only_allow_all(tmp_path: Path, flip_to: bool) -> None:
    text = BASE_TOML.replace("allow_all = false", f"allow_all = {str(not flip_to).lower()}")
    files = make_files(tmp_path, text)
    start = rules_of(text)

    result = _apply(
        files, replace(start, allow_all=flip_to), FakeAsk(True), base_hash=rules_hash(start)
    )

    after = files.config_path("desktop").read_text("utf-8")
    assert result.ok and rules_of(after) == replace(start, allow_all=flip_to)
    old, new = text.splitlines(), after.splitlines()
    assert [line for line in old if line not in new] == [f"allow_all = {str(not flip_to).lower()}"]
    assert [line for line in new if line not in old] == [f"allow_all = {str(flip_to).lower()}"]


def test_stale_or_changed_while_asking_writes_nothing(tmp_path: Path) -> None:
    files = make_files(tmp_path)
    proposal, config = replace(BASE, allow=("a.com", "z.com")), files.config_path("desktop")
    before = _bytes(files)

    wrong = _apply(files, proposal, FakeAsk(True), base_hash="0" * 64)
    assert (wrong.reason, _bytes(files)) == ("stale", before)

    def rewrite_while_open(title: str, message: str) -> bool:
        config.write_text(BASE_TOML.replace('"b.com"', '"b.com", "evil.com"'), encoding="utf-8")
        return True

    result = _apply(files, proposal, rewrite_while_open)
    assert result.reason == "stale"
    assert "z.com" not in config.read_text("utf-8")
    assert files.record_path("desktop").read_bytes() == before[1]


GOOD = rules_to_json(BASE)


@pytest.mark.parametrize(
    ("reason", "raw", "profile", "error_key"),
    [
        ("invalid", {**GOOD, "allow": ["https://x.com"]}, "desktop", "allow"),
        ("invalid", {**GOOD, "allow_secret_fields": True}, "desktop", "rules"),
        ("too_long", {**GOOD, "allow": [f"h{n}.com" for n in range(300)]}, "desktop", None),
        ("not_editable", GOOD, "jobs", None),
    ],
    ids=["bad-host", "secret-fields-key", "too-many-changes", "jobs-file-missing"],
)
def test_refused_before_any_dialog(tmp_path: Path, reason, raw, profile, error_key) -> None:
    files, ask = make_files(tmp_path), FakeAsk(True)
    before = _bytes(files)

    result = apply_rules(ApplyRequest(profile, raw, rules_hash(BASE)), ask, files, lambda: NOW)

    assert result.reason == reason
    assert error_key is None or error_key in result.errors
    assert ask.calls == [] and _bytes(files) == before


def test_missing_desktop_file_starts_from_the_example(tmp_path: Path) -> None:
    files = RulesFiles(tmp_path)
    example = (TOOL_ROOT / "browser.example.toml").read_text(encoding="utf-8")
    files.example_path().write_text(example, encoding="utf-8")
    default = rules_from_settings(Settings())
    proposal = replace(default, allow=("x.com",))

    result = _apply(files, proposal, FakeAsk(True), base_hash=rules_hash(default))

    text = files.config_path("desktop").read_text("utf-8")
    assert result.ok and tomllib.loads(text)["policy"]["allow"] == ["x.com"]
    assert [ln for ln in example.splitlines() if ln.startswith("#")] == [
        ln for ln in text.splitlines() if ln.startswith("#")
    ]
