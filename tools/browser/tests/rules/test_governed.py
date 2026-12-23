"""Which rules are in force: the file's, held to the approved record. tmp_path only."""

import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from browser_tool.config import settings_from_dict
from browser_tool.rules import (
    STRICT_RULES,
    RulesFiles,
    governed_settings,
    rules_from_settings,
    rules_to_json,
)
from browser_tool.rules.diff import diff_rules, is_loosening

NOW = datetime(2026, 12, 16, tzinfo=UTC)
RECORDED = replace(STRICT_RULES, allow=("a.com",))
MISSING, BROKEN = "missing", "broken"


def _put_record(files: RulesFiles, record: object) -> None:
    path = files.record_path("desktop")
    path.parent.mkdir(parents=True)
    if record == BROKEN:
        path.write_text("{not json", encoding="utf-8")
    else:
        body = {"version": 1, "rules": rules_to_json(record)}
        path.write_text(json.dumps(body), encoding="utf-8")


ALLOW_X = {"policy": {"allow": ["x.com"]}}


@pytest.mark.parametrize(
    ("record", "adopt", "file", "governed", "expect_allow", "expect_pending", "adopted"),
    [
        (MISSING, True, ALLOW_X, True, ("x.com",), False, True),
        (MISSING, False, ALLOW_X, True, ("x.com",), False, False),
        # File stricter than the record: the file wins.
        (RECORDED, False, {}, True, (), False, False),
        # File looser than the record: the record's rules hold, the extra site is pending.
        (
            RECORDED,
            False,
            {"policy": {"allow": ["a.com", "evil.com"]}},
            True,
            ("a.com",),
            True,
            False,
        ),
        # Unreadable record counts as STRICT: a looser file is replaced by it.
        (BROKEN, False, {"policy": {"allow": ["a.com"]}}, True, (), True, False),
        # ...but a file at least as strict as STRICT applies.
        (BROKEN, False, {"gates": {"patterns": ["cancel"]}}, True, (), False, False),
        # Another config path is not governed at all.
        (MISSING, True, ALLOW_X, False, ("x.com",), False, False),
        # Regression: rules the strict reader refuses must not be adopted as an unreadable record.
        (MISSING, True, {"gates": {"confirm_timeout_s": 5}}, True, (), False, False),
        (
            MISSING,
            True,
            {"gates": {"no_confirm_origins": ["https://x.com/p"]}},
            True,
            (),
            False,
            False,
        ),
    ],
)
def test_rules_in_force(
    tmp_path: Path, record, adopt, file, governed, expect_allow, expect_pending, adopted
) -> None:
    files = RulesFiles(tmp_path)
    if record != MISSING:
        _put_record(files, record)
    config = files.config_path("desktop") if governed else tmp_path / "other.toml"
    settings = settings_from_dict(file)

    result = governed_settings(settings, config, adopt=adopt, files=files, now=lambda: NOW)

    assert result.settings.policy.allow == expect_allow
    assert bool(result.pending) is expect_pending
    assert (record == MISSING and files.record_path("desktop").is_file()) is adopted
    if adopted:
        saved = json.loads(files.record_path("desktop").read_text(encoding="utf-8"))
        assert saved["how"] == "first start"
        assert saved["rules"] == rules_to_json(rules_from_settings(settings))


def test_unreadable_record_keeps_the_files_ask_patterns(tmp_path: Path) -> None:
    files = RulesFiles(tmp_path)
    _put_record(files, BROKEN)
    settings = settings_from_dict(
        {"policy": {"allow": ["a.com"], "deny": ["b.com"]}, "gates": {"patterns": ["cancel"]}}
    )
    file_rules = rules_from_settings(settings)

    result = governed_settings(
        settings, files.config_path("desktop"), adopt=False, files=files, now=lambda: NOW
    )

    # STRICT plus only the file's tightenings; the allowed site is dropped.
    forced = rules_from_settings(result.settings)
    assert forced == replace(STRICT_RULES, deny=file_rules.deny, patterns=file_rules.patterns)
    assert not is_loosening(diff_rules(STRICT_RULES, forced))
    assert result.pending
