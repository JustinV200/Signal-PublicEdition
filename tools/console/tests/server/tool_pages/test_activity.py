"""The activity log: capped, paged newest first, path-safe and text-safe."""

import pytest

from signal_console.server.tool_pages import ActivityLog
from signal_console.server.tool_pages.frame.activity import (
    COMPACT_AT_LINES,
    KEEP_ROWS,
    MAX_TEXT_CHARS,
    PAGE_ROWS,
)


def _at(number: int) -> str:
    return f"2026-12-15T10:00:00.{number:06d}+00:00"


def test_log_keeps_newest_first_pages_back_and_caps(tmp_path):
    log = ActivityLog(tmp_path)
    total = 2 * COMPACT_AT_LINES + 50
    for number in range(total):
        log.append("usage", "saved", f"row {number}", at=_at(number))

    lines = (tmp_path / "usage.jsonl").read_text(encoding="utf-8").splitlines()
    rows, more = log.read("usage")
    older, _ = log.read("usage", before=rows[-1]["at"])

    assert KEEP_ROWS <= len(lines) <= COMPACT_AT_LINES
    assert [r["text"] for r in rows[:2]] == [f"row {total - 1}", f"row {total - 2}"]
    assert len(rows) == PAGE_ROWS and more
    assert older[0]["text"] == f"row {total - 1 - PAGE_ROWS}"


@pytest.mark.parametrize("tool", ["../x", "a/b", "-x", "A"])
def test_log_refuses_a_tool_id_that_is_a_path(tmp_path, tool):
    folder = tmp_path / "activity"
    with pytest.raises(ValueError):
        ActivityLog(folder).append(tool, "saved", "x")
    assert not list(tmp_path.rglob("*.jsonl"))


def test_log_strips_control_and_bidi_and_cuts_text(tmp_path):
    log = ActivityLog(tmp_path)
    log.append("usage", "saved", "\x1b[31mhi‮" + "a" * 500)

    (row,), _ = log.read("usage")

    assert "\x1b" not in row["text"] and "‮" not in row["text"]
    assert len(row["text"]) == MAX_TEXT_CHARS


def test_log_cleans_tags_and_leaves_untagged_rows_alone(tmp_path):
    log = ActivityLog(tmp_path)
    log.append("mail", "mail", "tagged", tags={"account": "per‮sonal", "direction": "in", "n": 5})
    log.append("mail", "mail", "plain")

    plain, tagged = log.read("mail")[0]

    assert tagged["tags"] == {"account": "personal", "direction": "in"}
    assert "tags" not in plain


def test_a_damaged_byte_spoils_its_line_and_many_rows_still_page(tmp_path):
    (tmp_path / "rooms.jsonl").write_bytes(b"\xff\xfe not a row\n")
    log = ActivityLog(tmp_path)

    log.append_many("rooms", [("shared", f"row {number}") for number in range(PAGE_ROWS + 5)])

    rows, more = log.read("rooms")
    older, _ = log.read("rooms", before=rows[-1]["at"])
    assert len(rows) == PAGE_ROWS and more
    assert [row["text"] for row in older] == [f"row {number}" for number in range(4, -1, -1)]


def test_a_batch_right_after_a_row_hides_nothing_from_paging(tmp_path):
    log = ActivityLog(tmp_path)
    log.append("rooms", "saved", "first")
    log.append_many("rooms", [("shared", f"row {number}") for number in range(PAGE_ROWS + 5)])

    seen, before, more = [], None, True
    while more:
        rows, more = log.read("rooms", before=before)
        seen += [row["text"] for row in rows]
        before = rows[-1]["at"]

    assert sorted(seen) == sorted(["first", *(f"row {number}" for number in range(PAGE_ROWS + 5))])


def test_one_big_batch_is_trimmed_to_the_newest(tmp_path):
    log = ActivityLog(tmp_path)
    total = COMPACT_AT_LINES + 10

    log.append_many("rooms", [("shared", f"row {number}") for number in range(total)])

    rows, more = log.read("rooms", limit=total)
    assert not more
    assert [row["text"] for row in rows] == [
        f"row {number}" for number in range(total - 1, total - 1 - KEEP_ROWS, -1)
    ]


def test_rows_sharing_a_time_at_the_page_boundary_all_show(tmp_path):
    log = ActivityLog(tmp_path)
    older, shared, newer = 3, 5, PAGE_ROWS - 2
    times = [_at(1)] * older + [_at(2)] * shared + [_at(3 + n) for n in range(newer)]
    for number, at in enumerate(times):
        log.append("usage", "saved", f"row {number}", at=at)

    rows, more = log.read("usage")
    rest, rest_more = log.read("usage", before=rows[-1]["at"])

    assert (len(rows), more) == (newer + shared, True)
    assert (len(rest), rest_more) == (older, False)
    assert len({row["text"] for row in [*rows, *rest]}) == len(times)


def test_ties_reaching_the_end_of_the_log_leave_nothing_more(tmp_path):
    log = ActivityLog(tmp_path)
    for number in range(PAGE_ROWS + 5):
        log.append("usage", "saved", f"row {number}", at=_at(1))

    rows, more = log.read("usage")

    assert (len(rows), more) == (PAGE_ROWS + 5, False)
