"""The systemd backend of `setup autostart`: unit-file text, and enable/disable through a
fake `run` (nothing here runs systemctl or touches ~/.config)."""

from pathlib import Path

import pytest

from signal_setup.autostart.backends import (
    SystemdScheduler,
    UnitSpec,
    render_desktop,
    write_units,
)
from signal_setup.autostart.backends.unit_files import render_service, render_timer
from signal_setup.autostart.scheduler import TaskState

LOGON = {"kind": "logon"}
DAEMON = UnitSpec(
    "signal-desk", "Desk", ("/usr/bin/uv", "run", "--project", "my tools", ";", "desk"), "/srv/100%"
)
EVERY_10 = UnitSpec("signal-sync", "Sync", ("/usr/bin/uv", "run", "sync"), interval="10min")
DAILY = UnitSpec("signal-digest", "Digest", ("/bin/run", "50%$"), calendar="*-*-* 09:00")


@pytest.mark.parametrize(
    ("spec", "service", "timer"),
    [
        # A daemon: restarts on failure, wanted by the target, quoted arguments, no timer.
        (
            DAEMON,
            [
                'ExecStart=/usr/bin/uv run --project "my tools" ";" desk',
                "Type=simple",
                "Restart=on-failure",
                "RestartSec=60",
                "SuccessExitStatus=143",
                "PartOf=signal.target",
                "WantedBy=signal.target",
                "WorkingDirectory=/srv/100%%",
            ],
            [],
        ),
        # An interval timer: a oneshot service with no [Install]; the timer starts a minute
        # after the user manager does, then each interval after the last run.
        (
            EVERY_10,
            ["Type=oneshot"],
            ["OnUnitActiveSec=10min", "OnStartupSec=1min", "WantedBy=signal.target"],
        ),
        # A calendar timer is persistent; % and $ are doubled so systemd leaves them alone.
        (DAILY, ["ExecStart=/bin/run 50%%$$"], ["OnCalendar=*-*-* 09:00", "Persistent=true"]),
    ],
)
def test_unit_files_render(spec, service, timer):
    text = render_service(spec)
    assert all(line in text for line in service)
    if spec.has_timer:
        assert "[Install]" not in text and "Restart=" not in text
        assert "SuccessExitStatus=" not in text
        assert all(line in render_timer(spec) for line in timer)


def test_desktop_launcher_quotes_per_the_spec():
    desktop = render_desktop("Signal", ("/bin/app", "a b", "50%", "$x", "c\\d"))
    # A literal backslash needs four: the spec unescapes the string, then the quoting.
    assert 'Exec=/bin/app "a b" 50%% "\\$x" "c\\\\\\\\d"' in desktop
    assert "Terminal=false" in desktop


@pytest.mark.parametrize(
    "bad",
    [
        {"description": "x\n[Service]\nExecStart=/bin/evil"},
        {"argv": ("/bin/a", "b\rc")},
        {"working_dir": "/srv\nX=1"},
        {"name": "../evil"},
        {"description": "ends in a continuation\\"},
        {"argv": ("uv", "run")},
        {"argv": ("@/bin/a",)},
    ],
)
def test_unit_spec_refuses_injection(bad):
    with pytest.raises(ValueError):
        UnitSpec(**{"name": "signal-x", "description": "d", "argv": ("/bin/a",), **bad})
    with pytest.raises(ValueError):
        render_desktop("n\nExec=evil", ("/bin/a",))


def _fake_run(unit_states: dict[str, tuple[str, str]], calls: list[list[str]]):
    """A `run` answering `systemctl show` from {unit: (UnitFileState, ActiveState)}."""

    def run(argv):
        calls.append(list(argv))
        if argv[2] == "show":
            file_state, active = unit_states[argv[-1]]
            return (file_state if "UnitFileState" in argv[3] else active) + "\n"
        return ""

    return run


def test_scheduler_lists_enables_and_disables_units(tmp_path: Path):
    for spec in (DAEMON, EVERY_10):
        write_units(spec, tmp_path)
    # An enabled instance of a template exists only as a link in signal.target.wants.
    (tmp_path / "signal-console@.service").write_text("", encoding="utf-8")
    (tmp_path / "signal.target.wants").mkdir()
    (tmp_path / "signal.target.wants" / "signal-console@8790.service").write_text("")
    calls: list[list[str]] = []
    states = {
        "signal-desk.service": ("enabled", "active"),
        "signal-console@8790.service": ("enabled", "inactive"),
        "signal-sync.timer": ("disabled", "inactive"),
        "signal-sync.service": ("static", "activating"),
    }
    scheduler = SystemdScheduler(_fake_run(states, calls), tmp_path)

    # The timer's service and the template file are folded away; the timer is "running"
    # while its service runs.
    assert scheduler.states() == {
        "signal-console@8790.service": TaskState(True, False, when=LOGON),
        "signal-desk.service": TaskState(True, True, when=LOGON),
        "signal-sync.timer": TaskState(False, True, when={"kind": "interval", "minutes": 10}),
    }

    calls.clear()
    scheduler.enable("signal-sync.timer")
    scheduler.disable("signal-desk.service")
    scheduler.disable("signal-sync.timer")
    scheduler.start("signal-sync.timer")
    scheduler.stop("signal-sync.timer")
    assert calls == [
        ["systemctl", "--user", "enable", "--now", "signal-sync.timer"],
        ["systemctl", "--user", "disable", "signal-desk.service"],
        ["systemctl", "--user", "disable", "--now", "signal-sync.timer"],
        ["systemctl", "--user", "start", "signal-sync.service"],
        ["systemctl", "--user", "stop", "signal-sync.timer"],
        ["systemctl", "--user", "stop", "signal-sync.service"],
    ]


@pytest.mark.parametrize(("answer", "expected"), [("Linger=yes\n", True), ("Linger=no\n", False)])
def test_linger_check(tmp_path: Path, answer, expected):
    scheduler = SystemdScheduler(lambda argv: answer, tmp_path)
    assert scheduler.linger_enabled() is expected


def test_linger_check_treats_a_loginctl_error_as_off(tmp_path: Path):
    def failing(argv):
        raise RuntimeError("Failed to get user: no session")

    assert SystemdScheduler(failing, tmp_path).linger_enabled() is False


def test_install_writes_units_reloads_and_enables_the_target(tmp_path: Path):
    calls: list[list[str]] = []
    run = _fake_run({}, calls)
    note = SystemdScheduler(
        lambda argv: "Linger=no" if argv[0] == "loginctl" else run(argv), tmp_path
    ).install(EVERY_10)
    assert "enable-linger" in note

    assert {p.name for p in tmp_path.iterdir()} == {
        "signal.target",
        "signal-sync.service",
        "signal-sync.timer",
    }
    assert calls == [
        ["systemctl", "--user", "daemon-reload"],
        ["systemctl", "--user", "enable", "signal.target"],
    ]
