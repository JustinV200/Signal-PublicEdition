"""ending_run: which runs end a wait, by the trigger kind the wait saved."""

import pytest

from claude_sessions.daemon.waits.ending import ending_run
from claude_sessions.daemon.waits.store import Wait

SKIPPED_RUN = [{"item_id": "i-1", "result": "skipped"}]


@pytest.mark.parametrize(
    ("kind", "next_check", "ends"),
    [
        # `scheduler show` failed after add: no next_check, but the saved kind still says time.
        ("time", None, True),
        ("event", None, False),
        # An older waits file has no kind: fall back to next_check.
        (None, 1.0, True),
        (None, None, False),
    ],
)
def test_a_skipped_run_ends_only_a_time_wait(kind, next_check, ends) -> None:
    wait = Wait("w-1", "s-1", "x", 0.0, "i-1", next_check=next_check, kind=kind)

    assert (ending_run(wait, SKIPPED_RUN) is not None) is ends
