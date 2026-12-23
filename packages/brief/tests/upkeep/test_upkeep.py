"""Tests for stale waits, the brief config, legacy families, cleanup and the tidy ops."""

from datetime import timedelta
from pathlib import Path

import pytest
from support import at, log, make_paths

from signal_brief import (
    close_entries,
    compose,
    current_entries,
    legacy_family,
    mark_stale,
    render_text,
    reopen_entry,
    resolve_entry,
    revert_op,
    run_cleanup,
    stale_after,
)
from signal_brief.upkeep.config import DEFAULT_STALE_AFTER_DAYS

NOW = at(30, 12)
EXAMPLE_CONFIG = Path(__file__).parents[4] / "tools" / "brief" / "brief.example.toml"


def _undo(op: str) -> dict:
    return {"tool": "Bash", "args": {"command": f"brief revert {op}"}}


@pytest.mark.parametrize(
    ("days", "how", "config", "expected"),
    [
        (13, "open", "", (1, 0)),
        (14, "open", "", (0, 1)),
        (1, "marked", "", (0, 1)),
        (20, "resolved", "", (0, 0)),
        (4, "open", "[stale]\nafter_days = 3\n", (0, 1)),
    ],
)
def test_stale_split(tmp_path, days, how, config, expected) -> None:
    paths = make_paths(tmp_path)
    if config:
        (tmp_path / "brief.toml").write_text(config)
    when = NOW - timedelta(days=days)
    entry = log(paths, "waiting", "Approve it", when, key="w")
    if how == "marked":
        mark_stale(paths, [entry.ref], when)
    if how == "resolved":
        resolve_entry(paths, entry.ref, when)

    brief = compose(paths, now=NOW)
    assert (len(brief.items), len(brief.stale)) == expected
    assert brief.needs_you == expected[0]
    assert ("stale waits not shown" in render_text(brief).body) is bool(expected[1])


@pytest.mark.parametrize(
    ("text", "days"),
    [
        (None, 14),
        ("[stale]\nafter_days = 7\n", 7),
        ("[stale]\nafter_days = 0\n", 14),
        ('[stale]\nafter_days = "x"\n', 14),
        ("[stale\nbroken", 14),
        (b"\xff\xfe[stale]", 14),  # not UTF-8
        (EXAMPLE_CONFIG.read_text(encoding="utf-8"), DEFAULT_STALE_AFTER_DAYS),  # drift guard
    ],
)
def test_stale_after_config(tmp_path, text, days) -> None:
    if text is not None:
        (tmp_path / "brief.toml").write_bytes(text if isinstance(text, bytes) else text.encode())
    assert stale_after(make_paths(tmp_path)) == timedelta(days=days)


@pytest.mark.parametrize(
    ("first", "second", "other_source", "same"),
    [
        ("Digest 2026-12-03", "Digest 2026-12-04", False, True),
        ("Roles Dec 3", "Roles Dec 4", False, True),
        ("Approve PR 12", "Approve PR 13", False, False),
        ("Score 3-1", "Score 2-0", False, False),
        ("Section 3-1", "Section 4-2", False, False),
        ("Interview with Mon Corp", "Interview with Sun Corp", False, False),
        ("Digest Mon, 12/14", "Digest Tue, 12/15", False, True),
        ("Approve 2 junior roles", "Approve 3 junior roles", False, False),
        ("Approve it", "Approve it", True, False),
    ],
)
def test_legacy_family(tmp_path, first, second, other_source, same) -> None:
    paths = make_paths(tmp_path)
    one = log(paths, "waiting", first, NOW)
    two = log(paths, "waiting", second, NOW, source="managed" if other_source else "session")
    assert (legacy_family(one) == legacy_family(two)) is same


def test_cleanup_dry_run_apply_and_revert(tmp_path) -> None:
    paths = make_paths(tmp_path)
    for day in (3, 4, 5):
        log(paths, "waiting", f"Digest 2026-12-0{day}", NOW - timedelta(days=1))  # W1-W3
    log(paths, "waiting", "Approve PR 12", NOW - timedelta(days=1))  # W4
    log(paths, "waiting", "Ancient ask", NOW - timedelta(days=20))  # W5, stale

    before = paths.events.read_bytes()
    dry = run_cleanup(paths, NOW, False, _undo)
    assert paths.events.read_bytes() == before
    assert (dry.needs_you_before, dry.needs_you_after, dry.superseded, dry.stale_after) == (
        4,
        2,
        2,
        1,
    )
    assert [(g.kept, g.closed) for g in dry.groups] == [("W3", ("W1", "W2"))]

    applied = run_cleanup(paths, NOW, True, _undo)
    by_ref = {e.ref: e for e in current_entries(paths)}
    assert {r for r, e in by_ref.items() if e.reason == "superseded"} == {"W1", "W2"}
    assert by_ref[applied.decision_ref].content.undo == _undo(applied.op)
    assert by_ref["W1"].op == applied.op

    reopen_entry(paths, "W1", NOW)  # touched by hand since
    reverted = revert_op(paths, applied.op, NOW)
    assert [e.ref for e in reverted.changed] == ["W2"]
    assert all(not e.resolved for e in current_entries(paths) if e.ref.startswith("W"))


def test_tidy_ops_record_reason_and_op(tmp_path) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "First", NOW)
    log(paths, "waiting", "Second", NOW)

    closed = close_entries(paths, ["W1", "W9"], "duplicate", NOW)
    assert [(e.ref, e.reason) for e in closed.changed] == [("W1", "duplicate")]
    assert closed.skipped == ("W9",) and closed.changed[0].op == closed.op
    marked = mark_stale(paths, ["W2"], NOW)
    assert [(e.reason, e.resolved) for e in marked.changed] == [("stale", False)]
    with pytest.raises(ValueError):
        close_entries(paths, ["W2"], "bogus", NOW)
