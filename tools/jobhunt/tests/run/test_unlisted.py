"""Records no row names are reported once."""

import pytest

from jobhunt_tool.run.unlisted import report_unlisted


def test_each_unlisted_record_is_reported_once_and_a_failed_brief_tries_again(tmp_path):
    search, state = tmp_path / "search", tmp_path / "state" / "unlisted-records.json"
    (search / "applications").mkdir(parents=True)
    (search / "applications.csv").write_text(
        "status,notes\napplied,record: applications/listed.md\n", encoding="utf-8"
    )
    for name in ("listed.md", "lost.md"):
        (search / "applications" / name).write_text("x", encoding="utf-8")
    entries, lines = [], []

    def broken(_entry):
        raise OSError("brief is down")

    with pytest.raises(OSError):
        report_unlisted(search, state, lines.append, broken)
    report_unlisted(search, state, lines.append, entries.append)
    report_unlisted(search, state, lines.append, entries.append)
    (search / "applications" / "later.md").write_text("x", encoding="utf-8")
    report_unlisted(search, state, lines.append, entries.append)

    assert [(e.kind, e.detail) for e in entries] == [
        ("heads_up", "lost.md"),
        ("heads_up", "later.md"),
    ]
    assert entries[0].title.startswith("1 job applications may have been submitted")
