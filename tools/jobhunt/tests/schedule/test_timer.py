"""The systemd timer and the service's drop-in, against a fake systemctl."""

from pathlib import Path

import pytest

from jobhunt_tool.schedule import TaskError, timer
from jobhunt_tool.schedule.install import drop_in_text

WRITTEN = (
    "[Unit]\nDescription=x\n\n[Timer]\nOnCalendar=*-*-* 09,14,20:00:00\nPersistent=true\n"
    "\n[Install]\nWantedBy=signal.target\n"
)


class Systemctl:
    """Records each call; `state` answers `show`; `fails` names a verb that fails once."""

    def __init__(self, state="enabled", fails=None):
        self.state, self.fails, self.calls = state, fails, []
        self.stamped_at_start = False

    def __call__(self, argv, _timeout):
        verb = argv[2]
        if verb == "show":
            load = "not-found" if self.state is None else "loaded"
            return 0, f"LoadState={load}\nUnitFileState={self.state or ''}\n", ""
        self.calls.append(verb)
        if verb == "start":
            self.stamped_at_start = (timer.STAMP_DIR / f"stamp-{timer.TIMER}").exists()
        if verb == self.fails:
            self.fails = None
            return 1, "", "refused"
        return 0, "", ""


def _file():
    path = timer.UNIT_DIR / timer.TIMER
    path.write_text(WRITTEN, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("plan", "calendar"),
    [
        (
            {"times": ["09:00", "14:30"], "days": [], "daily": True},
            ["*-*-* 09:00:00", "*-*-* 14:30:00"],
        ),
        ({"times": ["09:00"], "days": ["mon", "wed"], "daily": False}, ["Mon,Wed *-*-* 09:00:00"]),
    ],
)
def test_times_are_set_and_a_passed_one_does_not_fire(plan, calendar):
    path, run = _file(), Systemctl()

    assert timer.apply_plan(plan, run) == "applied"

    lines = path.read_text("utf-8").splitlines()
    assert [x.partition("=")[2] for x in lines if x.startswith("OnCalendar")] == calendar
    assert "Persistent=true" in lines
    # Stopped before the reload, and marked as just run before the start, or a time that just
    # passed fires at once.
    assert run.calls == ["stop", "daemon-reload", "start"]
    assert run.stamped_at_start
    assert timer.read_task_times() == plan["times"]


@pytest.mark.parametrize(
    ("state", "word", "calls"),
    [("disabled", "off", ["daemon-reload"]), ("enabled", "on", None), (None, "missing", None)],
)
def test_a_disabled_timer_stays_stopped(state, word, calls):
    _file()
    run = Systemctl(state)
    assert timer.read_task_state(run) == word
    if calls:
        timer.apply_plan({"times": ["09:00"], "days": [], "daily": True}, run)
        assert run.calls == calls


def test_a_missing_timer_and_a_failed_start():
    plan = {"times": ["07:00"], "days": [], "daily": True}
    assert timer.apply_plan(plan, Systemctl()) == "missing"
    path, run = _file(), Systemctl(fails="start")

    with pytest.raises(TaskError, match="refused"):
        timer.apply_plan(plan, run)

    assert path.read_text("utf-8") == WRITTEN
    assert run.calls[-2:] == ["daemon-reload", "start"]


def test_a_timer_systemd_cannot_describe_is_left_alone():
    path = _file()

    with pytest.raises(TaskError, match="didn't say"):
        timer.apply_plan(
            {"times": ["07:00"], "days": [], "daily": True},
            lambda *_: (1, "", "no bus"),
        )

    assert path.read_text("utf-8") == WRITTEN


def test_the_drop_in_hides_the_vault_and_bounds_the_run():
    folders = [Path("/home/u/.local/share/signal-vault"), Path("/data/50%/signal-vault")]
    shown = [str(f).replace("%", "%%").replace("\\", "\\\\") for f in folders]
    assert drop_in_text(folders) == (
        "[Service]\n"
        f'InaccessiblePaths=-"{shown[0]}"\n'
        f'InaccessiblePaths=-"{shown[1]}"\n'
        "TimeoutStartSec=375min\n"
        "TimeoutStopSec=20\n"
    )
