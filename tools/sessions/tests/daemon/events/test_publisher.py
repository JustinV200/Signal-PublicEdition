"""AgentPublisher: turn ids, marking a cut-off reply interrupted, and id-less replies in history."""

import pytest

from claude_sessions.agents import AssistantText, TextDelta, ToolUse, TurnEnded
from claude_sessions.daemon.events import AgentPublisher, EventBus

FAILED = TurnEnded("c-1", "", True, "interrupted", None)
SUCCEEDED = TurnEnded("c-1", "", False, None, None)


async def _published(
    publisher: AgentPublisher, bus: EventBus, events: list, is_interrupted: bool = False
) -> list[dict]:
    """Every bus event the publisher sends for these events (then an interrupt, if asked)."""
    subscription = bus.subscribe("other")
    for event in events:
        publisher.publish(event)
    if is_interrupted:
        publisher.interrupt()
    subscription.close()  # Reading then stops after what was published.
    return [event async for event in subscription]


@pytest.mark.parametrize(
    ("events", "expected"),
    [
        # Cut off mid-stream: the deltas' text comes back whole, marked interrupted.
        ([TextDelta("m1", "Hel"), TextDelta("m1", "lo"), FAILED], ("m1", 0, "Hello")),
        # The CLI sent the cut-off text whole first (the interrupt recording): same part, marked.
        ([TextDelta("m1", "Hel"), AssistantText("Hel", "m1"), FAILED], ("m1", 0, "Hel")),
        # A second text block of the same message is part 1.
        ([AssistantText("A", "m1"), TextDelta("m1", "B"), FAILED], ("m1", 1, "B")),
        # Text finished before a tool call wasn't cut off; a successful turn marks nothing.
        ([AssistantText("A", "m1"), ToolUse("t1", "Bash", {}), FAILED], None),
        ([TextDelta("m1", "A"), AssistantText("A", "m1"), SUCCEEDED], None),
        # Stopped or crashed mid-stream (no TurnEnded): the session calls interrupt().
        ([TextDelta("m1", "Hel")], ("m1", 0, "Hel")),
    ],
    ids=["deltas-only", "whole-then-failed", "second-part", "after-tool-call", "succeeded", "stop"],
)
@pytest.mark.asyncio
async def test_a_cut_off_reply_is_marked_interrupted_once(events, expected) -> None:
    bus = EventBus()
    publisher = AgentPublisher(bus, "s-1")
    turn_id = publisher.start_turn()

    # The session also calls interrupt() after a failed turn; it must not mark the part twice.
    published = await _published(publisher, bus, events, is_interrupted=True)

    interrupted = [e for e in published if e["type"] == "message" and e["interrupted"]]
    if expected is None:
        assert interrupted == []
    else:
        assert [(e["message_id"], e["part"], e["text"]) for e in interrupted] == [expected]
    # Every event of the prompted turn carries its id; a turn the agent starts itself has none.
    assert {e["turn_id"] for e in published} == {turn_id}
    publisher.end_turn()
    later = await _published(publisher, bus, [AssistantText("a background agent finished")])
    assert later[0]["turn_id"] is None


@pytest.mark.asyncio
async def test_id_less_replies_of_separate_turns_are_all_kept() -> None:
    # Regression: every turn's id-less reply keyed (None, 0), so each replaced the last.
    bus = EventBus()
    publisher = AgentPublisher(bus, "s-1")
    for text in ("one", "two"):
        publisher.start_turn()
        await _published(publisher, bus, [AssistantText(text), SUCCEEDED])
        publisher.end_turn()
    publisher.start_turn()
    await _published(publisher, bus, [AssistantText("thr")], is_interrupted=True)

    # The interrupted re-send of the last one still replaces it rather than adding a copy.
    kept = [(m["text"], m["interrupted"]) for m in bus.history.messages("s-1")]
    assert kept == [("one", False), ("two", False), ("thr", True)]
