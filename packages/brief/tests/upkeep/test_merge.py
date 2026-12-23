"""Tests for the merge op: it folds waits into one, revert splits them, a touched merge refuses."""

import pytest
from support import at, log, make_paths

from signal_brief import compose, current_entries, merge_entries, resolve_entry, revert_op

NOW = at(21, 12)


def test_merge_then_revert_restores_the_sources(tmp_path) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "Review PR 41", at(20, 9), untrusted=True)
    log(paths, "waiting", "Console PR needs you", at(20, 10), priority="high", detail="more")
    assert compose(paths, now=NOW).needs_you == 2

    result = merge_entries(paths, ["W1", "W2"], "W2", NOW)

    merged, *closed = result.changed
    assert [e.ref for e in closed] == ["W1", "W2"]
    assert all(e.resolved and e.reason == "duplicate" and e.op == result.op for e in closed)
    content = merged.content
    assert (content.title, content.priority, content.untrusted) == (
        "Console PR needs you",
        "high",
        True,
    )
    assert "W1, W2" in content.detail and result.op in content.detail
    assert merged.op == result.op and not merged.resolved
    assert compose(paths, now=NOW).needs_you == 1

    revert_op(paths, result.op, NOW)

    states = {e.ref: e.resolved for e in current_entries(paths)}
    assert states == {"W1": False, "W2": False, merged.ref: True}
    assert compose(paths, now=NOW).needs_you == 2


@pytest.mark.parametrize(
    ("refs", "title_from"),
    [
        (["W1"], None),
        (["W1", "W9"], None),
        (["W1", "W3"], None),  # W3 is resolved
        (["W1", "N1"], None),  # not a wait
        (["W1", "W2"], "W3"),  # title_from outside the refs
    ],
)
def test_merge_refuses_bad_input(tmp_path, refs, title_from) -> None:
    paths = make_paths(tmp_path)
    for title in ("One", "Two", "Three"):
        log(paths, "waiting", title, at(20, 9))
    log(paths, "new", "Grades posted", at(20, 9))
    resolve_entry(paths, "W3", at(20, 10))
    before = current_entries(paths)

    with pytest.raises(ValueError):
        merge_entries(paths, refs, title_from, NOW)

    assert current_entries(paths) == before


def test_revert_refuses_when_the_merged_wait_changed(tmp_path) -> None:
    paths = make_paths(tmp_path)
    log(paths, "waiting", "One", at(20, 9))
    log(paths, "waiting", "Two", at(20, 9))
    result = merge_entries(paths, ["W1", "W2"], None, NOW)
    resolve_entry(paths, result.changed[0].ref, NOW)

    with pytest.raises(ValueError, match="changed since"):
        revert_op(paths, result.op, NOW)

    assert all(e.resolved for e in current_entries(paths))
