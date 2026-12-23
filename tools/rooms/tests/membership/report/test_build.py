"""Only ticked content leaves, and a tool is shared only when the room can use it."""

from itertools import combinations

import pytest

from signal_rooms.membership.report.build import RoomSharing, build_report
from signal_rooms.membership.report.optin import OptIn

_PARTS = ("files", "information", "scripts")


def test_unticked_parts_never_leave(facts):
    for size in range(len(_PARTS) + 1):
        for ticked in combinations(_PARTS, size):
            opt_in = OptIn(
                frozenset(ticked),
                ({"name": "budget.xlsx", "size": 3},),
                "some text",
                ({"name": "deploy", "about": None},),
            )
            report = build_report(facts, opt_in, RoomSharing("secure"))
            assert set(report["opt_in"]) == set(ticked)


@pytest.mark.parametrize(
    ("sharing", "shared"),
    [
        (RoomSharing("secure"), False),
        (RoomSharing("secure", ("mcp__mail__*",)), True),
        (RoomSharing("full_trust", full_auto=True), True),
        (RoomSharing("read_only_agent", ("mcp__mail__*",)), False),
    ],
)
def test_shared_follows_picks_and_mode(facts, sharing, shared):
    assert build_report(facts, OptIn(), sharing)["tools"][0]["shared"] is shared
