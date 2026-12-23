"""send_notice: a voice note the hub drops is rerouted (away: phone, asleep: brief)."""

import pytest

from signal_scheduler.client import ToolResult
from signal_scheduler.notify import send_notice

DROPPED = "audiohub: error: message not delivered: dropped: the owner is {why}"


@pytest.mark.parametrize(
    ("hub", "then", "delivered"),
    [
        (ToolResult(0, "Sent to the hub as message 7.", ""), None, True),
        (ToolResult(1, "", DROPPED.format(why="away")), "rcs", True),
        (ToolResult(1, "", DROPPED.format(why="asleep")), "brief", True),
        # A hub from before the rewording.
        (ToolResult(1, "", "message not delivered: dropped: Sam is away"), "rcs", True),
        (ToolResult(1, "", "audiohub: error: message not delivered: hub not running"), None, False),
    ],
    ids=["delivered", "dropped-away", "dropped-asleep", "old-wording", "hub-down"],
)
def test_voice_reroutes_only_a_dropped_note(tools, hub, then, delivered) -> None:
    tools.answers["audiohub notify"] = hub

    [delivery] = send_notice(["voice"], "Laundry is done", tools)

    assert delivery.is_delivered is delivered
    assert [call[0] for call in tools.calls] == ["audiohub", *([then] if then else [])]
    assert tools.calls[-1][-1] == "Laundry is done"  # the text goes last, after "--"
