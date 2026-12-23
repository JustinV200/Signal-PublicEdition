"""run_sleepmode runs a real subprocess: its stdout, the CLI's refusal line, or a timeout kill."""

import sys

import psutil
import pytest

from signal_console.actions import StepFailed, run_sleepmode, sleepmode_cli

# Stands in for the CLI: argv[1] picks what it does.
SCRIPT = (
    "import sys\n"
    "mode = sys.argv[1]\n"
    "if mode == 'ok':\n"
    "    print('done')\n"
    "elif mode == 'refuse':\n"
    "    print('INFO log line', file=sys.stderr)\n"
    "    print('sleepmode: the wake time 2026-12-15 07:00 has already passed', file=sys.stderr)\n"
    "    sys.exit(1)\n"
    "else:\n"
    "    sys.exit(1)\n"
)
FAKE_CLI = [sys.executable, "-c", SCRIPT]


@pytest.mark.parametrize(
    ("mode", "output", "error"),
    [
        ("ok", "done", None),
        ("refuse", None, "the wake time 2026-12-15 07:00 has already passed"),
        ("silent", None, "sleepmode exited 1"),
    ],
)
async def test_run_sleepmode_returns_output_or_the_clis_refusal(mode, output, error):
    if error is None:
        assert await run_sleepmode([mode], FAKE_CLI) == output
        return
    with pytest.raises(StepFailed) as failure:
        await run_sleepmode([mode], FAKE_CLI)
    assert str(failure.value) == error


# Starts a grandchild (like the keeper `sleep` leaves behind; it holds none of our pipes),
# writes its pid to argv[1], then hangs.
HANGING_CLI = (
    "import subprocess, sys, time\n"
    "quiet = dict(stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
    "sleeper = [sys.executable, '-c', 'import time; time.sleep(60)']\n"
    "grandchild = subprocess.Popen(sleeper, **quiet)\n"
    "open(sys.argv[1], 'w').write(str(grandchild.pid))\n"
    "time.sleep(60)\n"
)


async def test_timeout_kills_only_the_cli_process(tmp_path, monkeypatch):
    monkeypatch.setattr(sleepmode_cli, "TIMEOUT_S", 1.0)
    pid_file = tmp_path / "pid"
    with pytest.raises(StepFailed, match="didn't finish"):
        await run_sleepmode([str(pid_file)], [sys.executable, "-c", HANGING_CLI])

    grandchild = psutil.Process(int(pid_file.read_text()))
    try:
        assert grandchild.is_running()  # only the direct process was killed
    finally:
        grandchild.kill()
