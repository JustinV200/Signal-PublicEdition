"""data/tools.json's Linux side: no required PowerShell-only step on a `linux` tool, every
linux_argv names a real unit, and installing a unit enables it (through a fake systemctl)."""

from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import pytest

from signal_setup import progress, registry
from signal_setup.autostart import command, install_unit
from signal_setup.autostart.backends import SystemdScheduler, unit_files
from signal_setup.autostart.backends.unit_files import UnitSpec, render_service
from signal_setup.autostart.scheduler import TaskState

LINUX_TOOLS = [t for t in registry.load() if "linux" in t.platforms]


@pytest.mark.parametrize("tool", LINUX_TOOLS, ids=lambda t: t.id)
def test_a_linux_tool_has_no_powershell_only_required_step(tool) -> None:
    here = {s.id for s in progress.applicable_steps(tool, "linux")}
    missing = [s.id for s in tool.steps if not s.optional and s.kind == "run" and s.id not in here]
    assert not missing


def test_every_linux_argv_installs_a_unit_or_launcher_that_exists() -> None:
    known = {u.id for u in (*registry.units(), *registry.units("launchers"))}
    wanted = {
        s.linux_argv[s.linux_argv.index("signal_setup.autostart.install_unit") + 1]
        for t in registry.load()
        for s in t.steps
        if "signal_setup.autostart.install_unit" in s.linux_argv
    }
    # jobhunt's step is its own command, which writes a drop-in and then installs its unit.
    wanted.add("jobhunt")
    assert wanted == known


def test_only_linux_runs_the_linux_verify() -> None:
    jobhunt = registry.by_id("jobhunt")
    assert jobhunt.verify_for("linux")[-2:] == ("jobhunt", "status")
    assert jobhunt.verify_for("windows")[0] == "powershell"


def test_installing_the_console_enables_its_port_instance_and_the_launcher(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(install_unit.shutil, "which", lambda name: f"/home/me/.local/bin/{name}")
    calls: list[list[str]] = []
    scheduler = SystemdScheduler(lambda argv: calls.append(list(argv)) or "", tmp_path)
    units = {u.id: u for u in registry.units()}

    install_unit.install_unit(units["console"], "8791", scheduler)
    template = (tmp_path / "signal-console@.service").read_text("utf-8")
    assert "--port %i" in template and "/home/me/.local/bin/uv run" in template
    assert "Description=Signal console\n" in template
    # uv is off a user unit's PATH, so the daemon gets its folder to run `uv` by name.
    assert 'Environment="PATH=/home/me/.local/bin:%h/.local/bin:/usr/local/sbin:' in template
    assert ["systemctl", "--user", "enable", "signal-console@8791.service"] in calls
    # A calendar unit is managed as its timer.
    assert units["calendar-sync"].enabled_name("8791") == "signal-calendar-sync.timer"

    root = tmp_path / "repo"
    launcher = install_unit.install_launcher(
        registry.units("launchers")[0], "8791", tmp_path / "apps", root
    )
    text = launcher.read_text("utf-8")
    # A menu launches from $HOME, so the relative --project needs Path= to resolve.
    assert "open --port 8791" in text and f"Path={root}\n" in text


@pytest.mark.parametrize(
    ("program", "first"),
    [
        # A system uv still needs ~/.local/bin, where Claude Code installs `claude`.
        ("/usr/bin/uv", ""),
        # The home's own bin is that folder already: listed once.
        ("/home/me/.local/bin/uv", ""),
        ("/opt/100%/uv", "/opt/100%%:"),
    ],
)
def test_a_units_path_has_the_users_bin_once(monkeypatch, program: str, first: str) -> None:
    monkeypatch.setattr(unit_files.Path, "home", lambda: PurePosixPath("/home/me"))
    text = render_service(UnitSpec("signal-x", "x", (program, "run")))
    path = f"PATH={first}%h/.local/bin:{unit_files.STANDARD_PATH}"
    assert f'Environment="{path}"\n' in text


def test_autostart_finds_a_linux_unit_by_its_unit_file_name(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(command.platforms, "current", lambda: "linux")
    states = {"signal-console@8790.service": TaskState(enabled=True, running=False)}
    scheduler = SimpleNamespace(states=lambda: states, command_lines=list)
    row = next(r for r in command.rows(tmp_path, scheduler) if r["tool"] == "console")
    assert row["state"] == "on"
    # rcs has two entries, and Linux gets the unit one, not the PowerShell task.
    assert [e.unit for e in command.entries_here() if e.tool == "rcs"] == ["rcs"]
    # A disabled instance isn't linked, so systemd lists nothing: the template file says
    # the unit is installed, so the row reads "off", not "missing".
    (tmp_path / "signal-console@.service").write_text("")
    monkeypatch.setattr(command, "UNIT_DIR", tmp_path)
    off = SimpleNamespace(states=lambda: {}, command_lines=list)
    assert next(r for r in command.rows(tmp_path, off) if r["tool"] == "console")["state"] == "off"
