"""Tests for appending: refs and unseen entries through compaction, folding, the entry checks."""

import hashlib
import json
from dataclasses import asdict
from datetime import timedelta

import pytest
from support import UNDO, at, log, make_paths

from signal_brief import (
    NewEntry,
    append_entry,
    current_entries,
    mark_stale,
    reopen_entry,
    resolve_entry,
    to_iso,
)
from signal_brief.log import advance_through_locked, append_locked
from signal_brief.store import state_lock


def test_compaction_keeps_refs_stable_and_unseen_entries_however_old(tmp_path) -> None:
    paths = make_paths(tmp_path)
    start = at(1, 9)
    old_done = log(paths, "done", "Old cleanup", start, key="cleanup")
    advance_through_locked(paths, old_done.seq)  # the owner was briefed on the cleanup only
    wait = log(paths, "waiting", "Approve the purchase", start, key="buy")
    decision = log(paths, "decision", "Picked port 8790", start + timedelta(days=25), key="port")
    auto = log(paths, "new", "Grade posted", start)

    renamed = log(paths, "waiting", "Approve the bigger purchase", start, key="buy")
    same_again = log(paths, "waiting", "Approve the bigger purchase", start, key="buy")
    assert (wait.ref, decision.ref, auto.ref, auto.key) == ("W1", "D1", "N1", "auto:4")
    assert renamed.ref == "W1" and renamed.seq == 5
    assert same_again.seq == 5  # an unchanged re-log isn't rewritten

    # A week on, the append compacts: one line per key, and seen closed keys over 30 days
    # old go. The grade, as old but past the bookmark, stays until the owner is briefed on it.
    later = start + timedelta(days=33)  # a week after the day-25 append compacted
    log(paths, "done", "Old cleanup", later, key="other")
    refs = {entry.key: entry.ref for entry in current_entries(paths)}
    assert "cleanup" not in refs and old_done.ref == "F1"
    # F1 is never handed out again.
    assert refs == {"buy": "W1", "port": "D1", "auto:4": "N1", "other": "F2"}
    assert len(paths.events.read_text().splitlines()) == 4

    resolved = resolve_entry(paths, "w1", later)
    assert (resolved.ref, resolved.resolved) == ("W1", True)


@pytest.mark.parametrize(
    "new",
    [
        NewEntry("new", "Hidden" + chr(0x202E) + "txt.exe"),  # a format character
        NewEntry("new", "Two\nlines"),
        NewEntry("new", "x" * 141),
        NewEntry("new", "Bad key", key="Has Caps"),
        NewEntry("decision", "Chose something"),  # a decision needs an undo
        NewEntry("heads_up", "From mail", undo=UNDO, untrusted=True),
        NewEntry("done", "Odd undo", undo={"tool": "rm -rf", "args": {}}),
        NewEntry("waiting", "Bad family", family="Bad Caps"),
        NewEntry("waiting", "Reserved family", family="legacy:x"),
    ],
)
def test_bad_entries_are_refused(tmp_path, new) -> None:
    with pytest.raises(ValueError):
        append_entry(make_paths(tmp_path), new, at(20, 9))


def test_detail_may_have_line_breaks(tmp_path) -> None:
    entry = log(make_paths(tmp_path), "new", "Notes", at(20, 9), detail="one\ntwo")
    assert entry.content.detail == "one\ntwo"


def _raw(paths, kind: str, key: str, family: str, now):
    """Log without superseding (append_locked), to set up several open waits in one family."""
    with state_lock(paths):
        return append_locked(paths, NewEntry(kind, f"Item {key}", key=key, family=family), now)


def test_a_family_wait_supersedes_only_older_open_waits_in_its_family(tmp_path) -> None:
    paths = make_paths(tmp_path)
    now = at(20, 9)
    _raw(paths, "waiting", "open", "fam", now)
    _raw(paths, "waiting", "done", "fam", now)
    resolve_entry(paths, "done", now)
    _raw(paths, "waiting", "other", "other", now)
    _raw(paths, "heads_up", "alert", "fam", now)
    _raw(paths, "waiting", "marked", "fam", now)
    mark_stale(paths, ["marked"], now)

    new = log(paths, "waiting", "Newest", now + timedelta(hours=1), key="new", family="fam")
    states = {e.key: (e.resolved, e.reason) for e in current_entries(paths)}
    assert states == {
        "open": (True, "superseded"),
        "done": (True, "resolved"),
        "other": (False, ""),
        "alert": (False, ""),
        "marked": (True, "superseded"),
        "new": (False, ""),
    }
    ops = {e.op for e in current_entries(paths) if e.reason == "superseded"}
    assert len(ops) == 1 and ops != {""}

    before = paths.events.read_bytes()
    assert log(paths, "waiting", "Newest", now, key="new", family="fam").seq == new.seq
    assert paths.events.read_bytes() == before  # an unchanged re-log writes nothing

    reopened = reopen_entry(paths, "open", now)
    assert not reopened.resolved and reopened.seq > new.seq


def test_old_lines_without_new_fields_still_read_and_fold(tmp_path) -> None:
    paths = make_paths(tmp_path)
    old = NewEntry("waiting", "Old wait", key="old")
    shown = asdict(old)
    for name in ("family", "ask", "logger", "answer"):
        del shown[name]
    # The digest as written before those fields, reason, op and snoozed_until existed.
    digest = hashlib.sha256(json.dumps([shown, False], sort_keys=True).encode()).hexdigest()[:16]
    line = {"seq": 1, "ref": "W1", "at": to_iso(at(20, 9))} | shown
    # A second old line carries a bad ask and a bad logger: they read as defaults.
    bad = dict(line, seq=2, ref="W2", key="bad", ask={"type": "nope"}, logger="bad id!")
    paths.state_dir.mkdir(parents=True)
    lines = [line | {"resolved": False, "digest": digest}, bad | {"resolved": False, "digest": "x"}]
    paths.events.write_text("".join(json.dumps(item) + "\n" for item in lines))

    entry, bad_entry = current_entries(paths)
    assert (entry.content.family, entry.reason, entry.op) == ("", "", "")
    assert (entry.content.ask, entry.content.logger, entry.content.answer) == (None, "", "")
    assert entry.snoozed_until is None
    assert (bad_entry.content.ask, bad_entry.content.logger) == (None, "")
    assert log(paths, "waiting", "Old wait", at(20, 10), key="old").seq == 1  # not rewritten
