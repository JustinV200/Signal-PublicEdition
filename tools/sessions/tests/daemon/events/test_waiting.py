"""WaitingRequests through the bus: what a console that reconnects is told again, and what not."""

from claude_sessions.daemon.events import EventBus


def test_waiting_requests_hold_only_the_unanswered() -> None:
    bus = EventBus()
    bus.publish("s-1", None, "approval", {"id": "a1", "description": "x"})
    bus.publish("s-1", None, "approval", {"description": "no id"})  # skipped, not a crash
    bus.publish("s-2", None, "question", {"id": "q1"})
    bus.publish("s-2", None, "question_resolved", {"id": "q1"})
    assert [line["id"] for line in bus.waiting.lines()] == ["a1"]
    bus.forget("s-1")
    assert bus.waiting.lines() == []


def test_a_private_agents_request_comes_back_marked_so_only_the_console_may_show_it() -> None:
    bus = EventBus()
    bus.private_ids.add("s-1")
    bus.publish("s-1", None, "question", {"id": "q1", "text": "secret"})
    [line] = bus.waiting.lines()
    assert line["private"] is True and line["id"] == "q1"
