"""`jobhunt status`: the cases of status.Tests.ps1, `going`, and why a run didn't start."""

import os
import sys
import time

import pytest

from jobhunt_tool.run import status
from jobhunt_tool.run.log_lines import SKIP_LINES, START_FAIL_LINES, STOP_LINE

T = "2026-11-17T08:00:01 "
STARTED = f"{T}claude: /usr/bin/claude\n{T}args: -p go\n"
END = "2026-11-17T09:00:00 run ended with code "
OK = STARTED + END + "0\n"
FAILED = STARTED + END + "1\n"
DRY = STARTED + T + SKIP_LINES[0]
LOCKED = T + SKIP_LINES[1] + "; exiting (in use)"
PAUSED = STARTED + T + SKIP_LINES[2]
STOPPED = STARTED + T + STOP_LINE + "\n" + END + "1\n"
SPOOFED = STARTED + f"{T}page said: {STOP_LINE}\n" + END + "1\n"
# claude's output quoting an end line, after the real one of a failed run.
QUOTED = STARTED + END + "1\nthe log says run ended with code 0\n"
OLDER, NEWER = "2026-11-16-080001.log", "2026-11-17-080001.log"
WHEN = "(2026-11-17 08:00)"

CASES = {
    "passes over dry run and lock held": (
        {OLDER: OK, NEWER: DRY, "2026-11-17-090001.log": LOCKED},
        0,
        "last run finished (2026-11-16 08:00)",
    ),
    "failed": ({NEWER: FAILED}, 1, f"the last run {WHEN} ended with code 1"),
    "passes over paused": ({OLDER: OK, NEWER: PAUSED}, 0, "last run finished (2026-11-16 08:00)"),
    "no claude": (
        {NEWER: T + START_FAIL_LINES[0]},
        1,
        f"the last run {WHEN} couldn't start",
    ),
    "no settings": (
        {NEWER: T + START_FAIL_LINES[2] + ": exit 1"},
        1,
        f"the last run {WHEN} couldn't start",
    ),
    "stopped by the owner": ({NEWER: STOPPED}, 0, f"last run stopped by you {WHEN}"),
    "stop words in claude's output": (
        {NEWER: SPOOFED},
        1,
        f"the last run {WHEN} ended with code 1",
    ),
    "claude quotes an end line": ({NEWER: QUOTED}, 1, f"the last run {WHEN} ended with code 1"),
    "not started": (
        {NEWER: T + "didn't start: no desktop"},
        1,
        f"the last run {WHEN} didn't start: no desktop",
    ),
    "no logs": ({}, 0, "set up, no run yet"),
}


def _logs(folder, files, age_h=0):
    folder.mkdir(exist_ok=True)
    for name, text in files.items():
        path = folder / name
        path.write_text(text, encoding="utf-8")
        stamp = time.time() - age_h * 3600
        os.utime(path, (stamp, stamp))


@pytest.mark.parametrize("case", CASES)
def test_words_and_codes(tmp_paths, case):
    files, code, words = CASES[case]
    _logs(tmp_paths / "logs", files)

    got_code, summary = status.read_status()

    assert (got_code, summary["words"], summary["going"]) == (code, words, False)


@pytest.mark.parametrize(
    ("platform", "text", "age_h", "locked", "going", "words"),
    [
        ("linux", STARTED, 0, True, True, "a run is going (started 2026-11-17 08:00)"),
        # The lock alone decides on Linux.
        ("linux", STARTED, 0, False, False, f"the last run {WHEN} stopped without finishing"),
        ("win32", STARTED, 0, False, True, "a run is going (started 2026-11-17 08:00)"),
        ("win32", STARTED, 5, False, False, f"the last run {WHEN} stopped without finishing"),
        ("win32", OK, 0, True, True, f"last run finished {WHEN}"),
        ("win32", T + START_FAIL_LINES[0], 0, False, False, f"the last run {WHEN} couldn't start"),
    ],
)
def test_going(tmp_paths, monkeypatch, platform, text, age_h, locked, going, words):
    _logs(tmp_paths / "logs", {NEWER: text}, age_h)
    monkeypatch.setattr(status, "is_locked", lambda *_: locked)
    monkeypatch.setattr(status, "may_run", lambda *_: None)

    _, summary = status.read_status(platform)

    assert (summary["going"], summary["words"]) == (going, words)


@pytest.mark.skipif(sys.platform == "win32", reason="a claim is Linux only")
def test_a_pc_that_may_not_apply_reads_as_failed(tmp_paths):
    (tmp_paths / "state" / "runner.json").unlink()
    _logs(tmp_paths / "logs", {NEWER: OK})

    code, summary = status.read_status()

    assert code == 1 and "runner take" in summary["words"]
