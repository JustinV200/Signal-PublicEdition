"""Tests for the rule plan, the proposal filter and the one-op apply."""

import json
from dataclasses import replace
from datetime import timedelta

import pytest
from support import at, log, make_paths

from signal_brief import (
    Close,
    MergeGroup,
    TriagePlan,
    apply_triage,
    compose,
    current_entries,
    parse_proposals,
    resolve_entry,
    revert_op,
    rule_plan,
    snooze_entries,
    stale_after,
)

NOW = at(30, 12)


def _undo(op: str) -> dict:
    return {"tool": "Bash", "args": {"command": f"brief revert {op}"}}


def test_rule_plan_closes_copies_but_never_protected(tmp_path) -> None:
    paths = make_paths(tmp_path)
    for title in ("Tidy the README", "Tidy the README"):  # W1, W2
        log(paths, "waiting", title, at(29, 9))
    # Dates over 48 hours ahead, so the deadline rule leaves them free.
    log(paths, "waiting", "Standup notes for 2026-11-20", at(29, 9))  # W3
    log(paths, "waiting", "Standup notes for 2026-11-27", at(29, 9))  # W4
    for title in ("Reply to Sam", "Reply to Sam"):  # W5, W6: protected (sends)
        log(paths, "waiting", title, at(29, 9))

    # A snoozed copy is the owner's deliberate deferral: triage leaves it alone.
    for title in ("Book the room", "Book the room"):  # W7, W8
        log(paths, "waiting", title, at(29, 9))
    snooze_entries(paths, ["W7"], NOW + timedelta(days=1), at(29, 10))

    plan = rule_plan(current_entries(paths), NOW, stale_after(paths))

    assert plan.closes == (Close("W1", "W2", "duplicate"), Close("W3", "W4", "superseded"))


def _pool(tmp_path):
    paths = make_paths(tmp_path)
    for day in (29, 29, 29, 29, 21, 27):  # W5 was touched 9 days ago, W6 3 days ago
        log(paths, "waiting", f"Wait {day}", at(day, 9))
    for number in range(22):  # W7-W28, all old
        log(paths, "waiting", f"Old {number}", at(1, 9))
    return current_entries(paths)


def _merge(*refs: str, title_from: str) -> str:
    return json.dumps({"merge": [{"refs": list(refs), "title_from": title_from}]})


@pytest.mark.parametrize(
    ("answer", "merges", "stale", "refused"),
    [
        (_merge("W1", "W2", title_from="W2"), (MergeGroup(("W1", "W2"), "W2"),), (), 0),
        (_merge("W1", "W99", title_from="W1"), (), (), 1),  # outside the pool
        (_merge("W1", "W2", title_from="W3"), (), (), 1),  # title_from outside refs
        (
            '{"merge": [{"refs": ["W1", "W2"]}, {"refs": ["W2", "W3"]}]}',  # W2 reused
            (MergeGroup(("W1", "W2"), "W2"),),
            (),
            1,
        ),
        ('{"stale": ["W6", "W5"]}', (), ("W5",), 1),  # W6 was touched only 3 days ago
        (
            "Sure!\n```json\n" + _merge("W3", "W4", title_from="W3") + "\n```",
            (MergeGroup(("W3", "W4"), "W3"),),
            (),
            0,
        ),
        ("not json", (), (), 0),
        # The cap: only the first 20 of 22 refs pass.
        (json.dumps({"stale": [f"W{n}" for n in range(7, 29)]}), (), "cap", 2),
    ],
)
def test_parse_proposals_keeps_only_allowed(tmp_path, answer, merges, stale, refused) -> None:
    result = parse_proposals(answer, _pool(tmp_path), NOW)

    assert (result.merges, result.refused) == (merges, refused)
    assert result.stale == (tuple(f"W{n}" for n in range(7, 27)) if stale == "cap" else stale)
    assert bool(result.error) is (answer == "not json")


def _plan_paths(tmp_path):
    paths = make_paths(tmp_path)
    for title in ("Tidy the README", "Tidy the README", "Draft intro A", "Draft intro B"):
        log(paths, "waiting", title, at(29, 9), key=f"k{len(current_entries(paths)) + 1}")  # W1-W4
    log(paths, "waiting", "Old idea", at(21, 9))  # W5
    plan = TriagePlan(
        closes=(Close("W1", "W2", "duplicate"),),
        merges=(MergeGroup(("W3", "W4"), "W4"),),
        stale=("W5",),
    )
    return paths, plan


def test_apply_writes_one_op_and_revert_undoes_it(tmp_path) -> None:
    paths, plan = _plan_paths(tmp_path)
    before = paths.events.read_bytes()

    dry = apply_triage(paths, plan, NOW, _undo, apply=False)
    assert paths.events.read_bytes() == before and dry.op == ""

    report = apply_triage(paths, plan, NOW, _undo, apply=True)

    assert (dry.needs_you_before, dry.needs_you_after) == (5, 2) and report.trimmed == 3
    entries = {e.ref: e for e in current_entries(paths)}
    merged = entries[report.merged_refs[0]]
    assert merged.op == report.op and merged.content.title == "Draft intro B"
    assert [entries[r].op for r in ("W1", "W3", "W4", "W5")] == [report.op] * 4
    assert entries["W5"].reason == "stale" and entries["W3"].reason == "duplicate"
    decision = entries[report.summary_ref]
    assert decision.content.title == "Brief triage trimmed 3"
    assert decision.content.undo == _undo(report.op)
    assert compose(paths, now=NOW).needs_you == 2

    revert_op(paths, report.op, NOW)

    assert compose(paths, now=NOW).needs_you == 5
    closed = {e.ref: e.resolved for e in current_entries(paths)}
    assert closed[merged.ref] and not closed["W3"]  # the merged wait closes, its sources reopen


def test_apply_rechecks_under_the_lock(tmp_path) -> None:
    paths, plan = _plan_paths(tmp_path)
    log(paths, "waiting", "Another idea", at(21, 10))  # W6
    plan = replace(plan, stale=("W5", "W6"))
    resolve_entry(paths, "W1", NOW)  # the close's wait is gone
    log(paths, "waiting", "Draft intro C", at(30, 13), key="k4")  # W4 re-logged after the run began
    log(
        paths,
        "waiting",
        "Pay rent",
        NOW,
        key=next(e.key for e in current_entries(paths) if e.ref == "W5"),
    )  # W5 now protected

    report = apply_triage(paths, plan, NOW, _undo, apply=True)

    states = {e.ref: (e.resolved, e.reason) for e in current_entries(paths)}
    assert report.dropped == 3
    assert states["W3"] == (False, "") and states["W4"] == (False, "")
    assert states["W5"] == (False, "") and states["W6"] == (False, "stale")


def test_nothing_to_trim_logs_nothing(tmp_path) -> None:
    paths, _ = _plan_paths(tmp_path)
    before = paths.events.read_bytes()

    report = apply_triage(paths, TriagePlan(), NOW, _undo, apply=True)

    assert paths.events.read_bytes() == before
    assert (report.op, report.summary_ref) == ("", "")
