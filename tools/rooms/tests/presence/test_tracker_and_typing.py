"""Who counts as online and as typing, on a fake clock."""

from signal_rooms.presence.tracker import PresenceTracker
from signal_rooms.presence.typing_state import TypingState


def test_online_until_45_s():
    now = [100.0]
    tracker = PresenceTracker(lambda: now[0], lambda: now[0])
    tracker.load({"old": 5})
    assert not tracker.is_online("old") and tracker.last_seen("old") == 5
    tracker.heard("n")
    now[0] += 44
    assert tracker.is_online("n")
    now[0] += 2
    assert not tracker.is_online("n") and tracker.last_seen("n") == 100
    tracker.heard("n")
    tracker.said_goodbye("n")
    assert not tracker.is_online("n") and tracker.last_seen("n") == 146
    assert tracker.snapshot({"n"}) == {"n": 146} and tracker.last_seen("old") is None


def test_typing_expires_and_clears():
    now = [0.0]
    typers = TypingState(lambda: now[0])
    typers.set("r1", "a", True)
    now[0] = 1
    typers.set("r1", "b", True)
    typers.set("r2", "a", True)
    typers.set("r1", "a", True)  # typing on keeps the place in line
    assert typers.typing_in("r1") == ["a", "b"]
    typers.set("r1", "b", False)
    assert typers.typing_in("r1") == ["a"] and typers.typing_in("r2") == ["a"]
    now[0] = 6
    assert typers.typing_in("r1") == [] and typers.typing_in("r2") == []
