"""The Linux kiosk: the Hyprland dispatch and finding the browser (no desktop needed)."""

import json
import shlex
from pathlib import Path

import pytest

from whiteboard.display.screen import linux_kiosk
from whiteboard.display.screen.linux_processes import find_browser_pids

TOKEN_URL = "http://127.0.0.1:8770/board?token=sekrit"


def fake_hyprctl(monkeypatch: pytest.MonkeyPatch, workspace: dict, reply: str) -> list[str]:
    """Answer `monitors -j` with one output showing `workspace`; record the dispatches."""
    dispatched: list[str] = []

    def hyprctl(*args: str) -> str:
        if args[0] == "monitors":
            return json.dumps([{"name": "HDMI-A-1", "activeWorkspace": workspace}])
        dispatched.append(args[1])
        return reply

    monkeypatch.setattr(linux_kiosk, "hyprctl", hyprctl)
    return dispatched


@pytest.mark.parametrize(
    ("workspace", "selector"),
    [({"id": 2, "name": "2"}, "2 silent"), ({"name": "board"}, "name:board silent")],
)
def test_dispatch_runs_the_command_on_the_outputs_workspace(
    monkeypatch: pytest.MonkeyPatch, workspace: dict, selector: str
) -> None:
    dispatched = fake_hyprctl(monkeypatch, workspace, "ok")
    profile = Path('/tmp/a b "c" $HOME/edge-profile')
    command = linux_kiosk.linux_kiosk_command(Path("/usr/bin/chromium"), TOKEN_URL, profile)
    linux_kiosk.open_on_projector(command, "HDMI-A-1")
    quoted = json.dumps(shlex.join(command))
    assert dispatched == [f'hl.dsp.exec_cmd({quoted}, {{ workspace = "{selector}" }})']
    assert "--class=signal-whiteboard" in command
    assert command[-1] == TOKEN_URL


def test_a_warning_reply_raises_without_the_token(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_hyprctl(monkeypatch, {"id": 2, "name": "2"}, "warning: nothing done")
    with pytest.raises(OSError) as error:
        linux_kiosk.open_on_projector(["chromium", TOKEN_URL], "HDMI-A-1")
    assert "sekrit" not in str(error.value)


def test_only_the_browser_process_of_this_profile_is_found(tmp_path: Path) -> None:
    profile = tmp_path / "edge-profile"
    flag = f"--user-data-dir={profile.resolve()}"
    cmdlines = {
        "10": f"chromium --kiosk {flag} http://x",  # Chromium's space-joined form
        "11": f"chromium\0{flag}\0http://x\0",  # NUL-separated
        "12": f"chromium --type=renderer {flag} x",  # a helper
        "13": f"chromium {flag}-2 http://x",  # another profile
        "15": f"bash\0-c\0sleep 9; chromium {flag} x\0",  # only mentions it in an argument
    }
    for pid, cmdline in cmdlines.items():
        (tmp_path / "proc" / pid).mkdir(parents=True)
        (tmp_path / "proc" / pid / "cmdline").write_bytes(cmdline.encode())
    (tmp_path / "proc" / "14").mkdir()  # exited: no cmdline
    assert sorted(find_browser_pids(profile, tmp_path / "proc")) == [10, 11]
