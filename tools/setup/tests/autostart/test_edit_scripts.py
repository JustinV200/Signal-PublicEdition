"""The backends' remove and re-time calls: Windows scripts asserted as text, systemd against
a temp unit folder. Fake `run` functions only, so no real task or unit is touched."""

from pathlib import Path

import pytest

from signal_setup.autostart.backends import (
    SystemdScheduler,
    UnitSpec,
    WindowsScheduler,
    write_units,
)
from signal_setup.autostart.scheduler import AutostartRefused


def test_windows_edit_scripts():
    scripts: list[str] = []
    scheduler = WindowsScheduler(lambda script: scripts.append(script) or "")

    scheduler.remove("Signal mail digest")
    scheduler.set_daily("Signal mail digest", ["07:00", "19:00"])
    scheduler.set_interval("Signal calendar", 15)
    scheduler.remove("it's")

    assert "$folder.DeleteTask('Signal mail digest', 0)" in scripts[0]
    daily = scripts[1]
    assert "$def.Triggers.Clear()" in daily
    assert "@('07:00', '19:00')" in daily
    assert "Triggers.Create(2)" in daily
    assert "$def, 4, $null, $null, $def.Principal.LogonType)" in daily
    assert "'PT15M'" in scripts[2]
    assert "DeleteTask('it''s', 0)" in scripts[3]


def _systemd(tmp_path: Path, enabled: bool):
    calls: list[list[str]] = []

    stamps = tmp_path / "stamps"

    def run(argv):
        calls.append(list(argv))
        if argv[2] == "start":
            assert (stamps / f"stamp-{argv[3]}").exists(), "started before being marked as run"
        if argv[2] != "show":
            return ""
        if argv[3] == "--property=ActiveState":
            return "active\n" if enabled else "inactive\n"
        return "enabled\n" if enabled else "disabled\n"

    spec = UnitSpec("signal-sync", "Sync", ("/usr/bin/uv", "run", "sync"), interval="10min")
    write_units(spec, tmp_path)
    daily = UnitSpec("signal-mail", "Mail", ("/usr/bin/uv", "run", "m"), calendar="*-*-* 06:00:00")
    write_units(daily, tmp_path)
    write_units(UnitSpec("signal-desk", "Desk", ("/usr/bin/uv", "run", "desk")), tmp_path)
    return SystemdScheduler(run, tmp_path, stamps), calls


@pytest.mark.parametrize("enabled", [True, False])
def test_systemd_edit(tmp_path: Path, enabled):
    scheduler, calls = _systemd(tmp_path, enabled)
    timer = tmp_path / "signal-sync.timer"

    scheduler.set_interval("signal-sync.timer", 15)
    assert "OnUnitActiveSec=15min" in timer.read_text(encoding="utf-8")
    # Stopped before the reload, or a time that just passed fires at once.
    verbs = [argv[2] for argv in calls if argv[2] != "show"]
    assert verbs == (["stop", "daemon-reload", "start"] if enabled else ["daemon-reload"])

    scheduler.set_daily("signal-mail.timer", ["07:00", "19:00"])
    text = (tmp_path / "signal-mail.timer").read_text(encoding="utf-8")
    assert "OnCalendar=*-*-* 07:00:00\nOnCalendar=*-*-* 19:00:00" in text

    with pytest.raises(AutostartRefused):
        scheduler.set_interval("signal-desk.service", 15)  # no timer to edit
    with pytest.raises(AutostartRefused):
        scheduler.remove("signal-console@8790.service")

    calls.clear()
    scheduler.remove("signal-sync.timer")
    assert not (tmp_path / "signal-sync.timer").exists()
    assert not (tmp_path / "signal-sync.service").exists()
    assert calls[0] == ["systemctl", "--user", "disable", "--now", "signal-sync.timer"]
    assert calls[-1] == ["systemctl", "--user", "daemon-reload"]
