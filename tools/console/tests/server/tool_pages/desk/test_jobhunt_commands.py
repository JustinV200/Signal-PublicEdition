"""The job hunt page's commands on each OS."""

from types import SimpleNamespace

import pytest

from signal_console.paths import REPO_ROOT
from signal_console.server.tool_pages.desk.jobhunt import commands

SCRIPTS = str(REPO_ROOT / "tools" / "jobhunt")
POWERSHELL = ["powershell", "-NoProfile", "-NonInteractive"]


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_windows_keeps_its_scripts_and_linux_uses_the_cli(monkeypatch, platform):
    monkeypatch.setattr(commands, "sys", SimpleNamespace(platform=platform))

    status = commands.status_argv(REPO_ROOT)
    start = commands.start_argv("Signal job applications")
    stop = commands.stop_argv(REPO_ROOT)

    if platform == "win32":
        file = [*POWERSHELL, "-ExecutionPolicy", "Bypass", "-File"]
        assert status[:-1] == stop[:-1] == file
        assert status[-1].startswith(SCRIPTS) and status[-1].endswith("status.ps1")
        assert stop[-1].endswith("stop.ps1")
        command = "Start-ScheduledTask -TaskName 'Signal job applications'"
        assert start == [*POWERSHELL, "-Command", command]
    else:
        for argv, verb in ((status, "status"), (start, "run"), (stop, "stop")):
            assert argv[:4] == ["uv", "run", "--project", SCRIPTS]
            assert argv[-2:] == ["jobhunt", verb]
