"""The report schema is the security boundary: what a member may send us."""

import copy

import pytest

from signal_rooms.checks import CheckError
from signal_rooms.membership.report.build import RoomSharing, build_report
from signal_rooms.membership.report.optin import OptIn
from signal_rooms.membership.report.schema import check_report

_GOOD = "good"
_BIG = ["漢" * 120 + f"{i:03d}" for i in range(256)]  # within every cap, over 64 KiB


def _set(*path_and_value):
    *path, value = path_and_value

    def change(report: dict) -> None:
        target = report
        for step in path[:-1]:
            target = target[step]
        target[path[-1]] = value

    return change


@pytest.mark.parametrize(
    ("change", "error"),
    [
        (None, _GOOD),
        (_set("computer", "cpu", None), _GOOD),
        (_set("opt_in", "information", "two\nlines"), _GOOD),
        (_set("extra", 1), "not an allowed field"),
        (_set("author", "ab" * 32), "not an allowed field"),
        (_set("computer", "ram_gb", 31.5), "whole number"),
        (
            _set("tools", [{"id": f"t{i}", "name": "T", "shared": False} for i in range(65)]),
            "items",
        ),
        (_set("skills", ["a", "a"]), "unique"),
        (_set("computer", "os", "Win\x1b[2J"), "control"),
        (_set("opt_in", "information", "abc\u202ecba"), "control"),
        (_set("opt_in", "files", [{"name": "a\\b.txt", "size": 1}]), "shape"),
        (_set("skills", _BIG), "64 KiB"),
        (_set("skills", ["bad\ud800"]), r"skills: .*Unicode"),
        (_set("opt_in", "information", "x\ud83d"), r"information: .*Unicode"),
        (_set("opt_in", "files", [{"name": "a\ud800", "size": 1}]), r"name: .*Unicode"),
    ],
)
def test_report_table(facts, change, error):
    report = copy.deepcopy(build_report(facts, OptIn(), RoomSharing(None)))
    if change:
        change(report)
    if error == _GOOD:
        assert check_report(report) == report
    else:
        with pytest.raises(CheckError, match=error):
            check_report(report)
