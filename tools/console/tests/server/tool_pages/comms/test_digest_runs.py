"""The digest run phase from the log marks (`run_phase`); no I/O."""

import pytest

from signal_console.server.tool_pages.comms._digest_runs import RUN_LIMIT_S, RunMarks, run_phase

NOW = 1_800_000_000.0
ENDED = NOW - 60


@pytest.mark.parametrize(
    ("started", "since"),
    [
        (ENDED - 600, ENDED - 600),  # its own start, 10 min before the end
        (ENDED - (RUN_LIMIT_S + 60), ENDED),  # crashed before its start line: an old start
    ],
)
def test_a_saving_run_starts_at_its_own_start_line_only(started, since):
    marks = RunMarks(started_at=started, closed_at=ENDED, ended_at=ENDED, cost=None)

    assert run_phase(marks, None, None, NOW).since == since
