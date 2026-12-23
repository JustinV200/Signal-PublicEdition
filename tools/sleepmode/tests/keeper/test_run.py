"""Tests for the keeper's decisions, failing safe, and its command line."""

from datetime import datetime, timedelta

import pytest

import sleepmode.keeper.run as keeper_run
from sleepmode.cli import build_parser
from sleepmode.keeper import (
    EXIT,
    KEEP,
    KEEPER_ERROR,
    WAKE_LOST_STATE,
    WAKE_ON_INPUT,
    WAKE_ON_TIME,
    KeeperOptions,
    StateReading,
    decide,
    keeper_command,
    run_keeper,
)

MINE = StateReading(is_readable=True, is_asleep=True, session_id="mine")
NOW = datetime(2026, 10, 20, 7, 0, 30)


def _due(seconds_ago: float, session: str = "mine") -> StateReading:
    return StateReading(True, True, session, wake_at=NOW - timedelta(seconds=seconds_ago))


@pytest.mark.parametrize(
    ("reading", "has_input", "expected"),
    [
        (MINE, False, KEEP),
        (MINE, True, WAKE_ON_INPUT),
        (StateReading(is_readable=True, is_asleep=False, session_id="mine"), True, EXIT),
        (StateReading(is_readable=True, is_asleep=True, session_id="newer"), False, EXIT),
        (StateReading(is_readable=False), False, WAKE_LOST_STATE),
        (None, False, KEEP),  # a transient read error: try again
        (None, True, WAKE_ON_INPUT),
        (_due(30), False, WAKE_ON_TIME),  # the timer didn't: 30 s late
        (_due(29), False, KEEP),
        (_due(30), True, WAKE_ON_INPUT),
        (_due(3600, "newer"), False, EXIT),
    ],
)
def test_decide(reading: StateReading | None, has_input: bool, expected: str) -> None:
    assert decide(reading, "mine", has_input, NOW) == expected


def test_keeper_command_round_trips_through_the_cli_with_negative_x() -> None:
    options = KeeperOptions(
        "abc", ((-1920, 0, 1920, 1080),), True, 5.0, projector=(3840, 0, 1920, 1080)
    )
    args = build_parser().parse_args(keeper_command(options, python="python")[3:])
    parsed = (args.session, tuple(args.blackout), args.keep_display_on, args.grace)
    assert parsed == (options.session_id, options.rects, True, 5.0)
    assert args.projector == options.projector


def test_an_old_keeper_command_with_night_sky_still_parses() -> None:
    # Regression: MCP servers started before --night-sky went still pass it.
    args = build_parser().parse_args(
        ["keeper", "--session", "abc", "--grace", "5", "--night-sky", "--projector=0,0,10,10"]
    )
    assert (args.session, args.projector) == ("abc", (0, 0, 10, 10))


def test_black_windows_follow_its_own_sleeps_state_and_leaving_wakes_it(monkeypatch) -> None:
    opened: list[object] = []
    closed: list[object] = []

    class Windows:
        def __init__(self, rects: object) -> None:
            self.rects = rects
            opened.append(rects)

        def close(self) -> None:
            closed.append(self.rects)

    class Quiet:
        def __init__(self, grace_s: float, mouse: object) -> None: ...

        def has_new_input(self) -> bool:
            return False

        def close(self) -> None: ...

    dark = StateReading(True, True, "mine", ((0, 0, 10, 10),))
    moved = StateReading(True, True, "mine", ((5, 5, 10, 10),))
    # Not yet darkened, named twice, moved, gone, named again, then another sleep's windows.
    newer = StateReading(True, True, "newer", ((5, 5, 1, 1),))
    readings = iter([MINE, dark, dark, moved, MINE, dark, newer])
    for name, fake in [("BlackoutWindows", Windows), ("InputWatch", Quiet)]:
        monkeypatch.setattr(keeper_run, name, fake)
    for name in ("hold_awake", "release_awake", "pump_messages", "wait_for_messages"):
        monkeypatch.setattr(keeper_run, name, lambda *args: None)
    monkeypatch.setattr(keeper_run, "STATE_POLL_S", 0.0)

    options = KeeperOptions("mine", (), False, 5.0)
    wakes: list[tuple] = []
    assert run_keeper(options, lambda: next(readings), lambda *wake: wakes.append(wake)) == EXIT
    assert opened == closed == [((0, 0, 10, 10),), ((5, 5, 10, 10),), ((0, 0, 10, 10),)]
    # In case a sleep saved this session as asleep after all: it isn't left dark.
    assert wakes == [("keeper left", "mine")]


def test_a_failing_keeper_lets_go_of_the_screens_then_wakes(monkeypatch) -> None:
    events: list[object] = []

    class Windows:
        def __init__(self, rects: object) -> None:
            events.append("windows up")

        def close(self) -> None:
            events.append("windows closed")

    class BrokenWatch:
        def __init__(self, grace_s: float, mouse: object) -> None:
            events.append("hooks up")

        def has_new_input(self) -> bool:
            raise OSError("GetLastInputInfo failed")

        def close(self) -> None:
            events.append("hooks closed")

    monkeypatch.setattr(keeper_run, "hold_awake", lambda keep: events.append("held"))
    monkeypatch.setattr(keeper_run, "release_awake", lambda: events.append("released"))
    monkeypatch.setattr(keeper_run, "BlackoutWindows", Windows)
    monkeypatch.setattr(keeper_run, "InputWatch", BrokenWatch)
    monkeypatch.setattr(keeper_run, "pump_messages", lambda: None)
    monkeypatch.setattr(keeper_run, "wait_for_messages", lambda timeout_s: None)
    options = KeeperOptions("mine", ((0, 0, 10, 10),), False, 5.0)

    action = run_keeper(options, lambda: MINE, lambda *wake: events.append(wake))

    # The hooks, windows and keep-awake go before the wake, so nothing stays dark while it runs.
    assert action == KEEPER_ERROR
    assert events == [
        "held",
        "windows up",
        "hooks up",
        "hooks closed",
        "windows closed",
        "released",
        ("keeper error", "mine"),
    ]
