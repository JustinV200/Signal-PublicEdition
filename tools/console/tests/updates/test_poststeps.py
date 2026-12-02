"""Which post-steps an update's changed paths call for, and that a hung step is stopped."""

import sys
import time
from pathlib import Path

import pytest

from signal_console.updates.poststeps import (
    EXIT_TIMED_OUT,
    PostPlan,
    plan_post_steps,
    run_command,
)


@pytest.mark.parametrize(
    ("changed", "plan"),
    [
        (["README.md", "packages/tasks/src/x.py"], PostPlan()),
        (
            ["tools/mail/uv.lock", "tools/mail/src/mail/x.py", "tools/mail/web/pyproject.toml"],
            PostPlan(sync_tools=["mail"], other_tools=["mail"]),
        ),
        (
            ["tools/console/pyproject.toml", "tools/console/web/src/App.tsx"],
            PostPlan(sync_console=True, build_web=True),
        ),
        (
            ["tools/audiohub/pyproject.toml", "tools/whiteboard/src/w.py"],
            PostPlan(sync_tools=["audiohub"], restart_voice=True, other_tools=["whiteboard"]),
        ),
    ],
)
def test_plan_follows_the_changed_paths(changed: list[str], plan: PostPlan) -> None:
    assert plan_post_steps(changed) == plan


def test_a_hung_step_is_killed_with_its_children_at_the_timeout(tmp_path: Path) -> None:
    # The step starts a sleeping child, then sleeps itself: both must go at the timeout.
    script = (
        "import subprocess, sys, time;"
        "subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)']);"
        "time.sleep(60)"
    )
    started = time.monotonic()
    code = run_command([sys.executable, "-c", script], tmp_path, lambda line: None, timeout_s=1)
    assert code == EXIT_TIMED_OUT
    assert time.monotonic() - started < 20
