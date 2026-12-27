"""`jobhunt run` in the service, with a stand-in claude: what it logs, refuses and stops."""

import os
import re
import signal
import sys

import pytest

from jobhunt_tool.run import claude, runner, status

posix = pytest.mark.skipif(sys.platform == "win32", reason="the Linux runner")


@pytest.fixture
def service(tmp_paths, applicant, monkeypatch):
    """A tmp PC inside the service, its checks passing, with a stand-in claude on PATH."""
    search = tmp_paths / "life" / "areas" / "job-search"
    search.mkdir(parents=True)
    (search / "runbook.md").write_text("Run `tools/jobhunt/account.ps1`.\n", encoding="utf-8")
    (search / "profile.md").write_text("Me.\n", encoding="utf-8")
    cgroup = tmp_paths / "cgroup"
    cgroup.write_text("0::/user.slice/app.slice/signal-jobhunt.service\n", encoding="utf-8")
    stand_in = tmp_paths / "bin" / "claude"
    stand_in.parent.mkdir()
    stand_in.write_text("#!/bin/sh\nprintf 'stand-in ran'\n", encoding="utf-8")
    stand_in.chmod(0o755)
    monkeypatch.setenv("PATH", f"{stand_in.parent}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setattr(runner, "CGROUP_PATH", cgroup)
    monkeypatch.setattr(runner, "wait_for_desktop", lambda *_: {"WAYLAND_DISPLAY": "w"})
    monkeypatch.setattr(runner, "readable_vault", lambda _f: None)
    monkeypatch.setattr(runner, "past_list_words", lambda _r: None)
    monkeypatch.setattr(runner, "send_notices", lambda _r, _e, write: write("notices sent"))
    old = signal.getsignal(signal.SIGTERM)
    yield tmp_paths, stand_in
    signal.signal(signal.SIGTERM, old)


def _lines(tmp_paths):
    """The newest log's lines without their times."""
    log = sorted((tmp_paths / "logs").glob("*.log"))[-1]
    return [re.sub(r"^\d{4}-\d\d-\d\dT[\d:]{8} ", "", x) for x in log.read_text().splitlines()]


@posix
def test_a_clean_run_logs_in_order(service):
    tmp_paths, stand_in = service

    assert runner.do_run(False) == 0

    lines = _lines(tmp_paths)
    starts = ["Checking past applications", "questions sync: ", f"claude: {stand_in}"]
    starts.append("args: -p Read AGENTS.md, then ")
    assert [x.startswith(s) for x, s in zip(lines, starts, strict=False)] == [True] * 4
    assert ".runbook.md" in lines[3]
    assert lines[4:7] == ["notices sent", "stand-in ran", "run ended with code 0"]
    assert lines[7].startswith("questions sync: ")
    assert lines[8] == "notices sent"
    copy = next((tmp_paths / "logs").glob("*.runbook.md")).read_text("utf-8")
    assert "jobhunt account" in copy and "account.ps1`." not in copy


@posix
@pytest.mark.parametrize(
    ("broken", "line", "code"),
    [
        ("claim", "didn't start: this PC isn't the one that applies to jobs.", 0),
        ("vault", "didn't start: the vault can be read from this run;", 0),
        ("list", "didn't start: behind", 0),
        ("desktop", "didn't start: no desktop", 0),
        ("claude", "claude executable not found", 3),
        ("runbook", "couldn't read jobhunt's settings: ", 5),
        ("applicant", "couldn't read jobhunt's settings: Not set up yet", 5),
    ],
)
def test_each_refusal_is_logged_and_starts_nothing(service, monkeypatch, broken, line, code):
    tmp_paths, stand_in = service
    if broken == "claim":
        (tmp_paths / "state" / "runner.json").unlink()
    elif broken == "vault":
        monkeypatch.setattr(runner, "readable_vault", lambda _f: tmp_paths)
    elif broken == "list":
        monkeypatch.setattr(runner, "past_list_words", lambda _r: "behind")
    elif broken == "desktop":
        monkeypatch.setattr(runner, "wait_for_desktop", lambda *_: None)
    elif broken == "claude":
        monkeypatch.setattr(runner, "find_claude", lambda *_: None)
    elif broken == "applicant":
        (tmp_paths / "config.toml").unlink()
        # Nothing may be synced or written before the refusal.
        monkeypatch.setattr(runner, "_report_and_sync", lambda _log: pytest.fail("synced"))
    else:
        (tmp_paths / "life" / "areas" / "job-search" / "profile.md").write_text("PowerShell")
    started = []
    monkeypatch.setattr(runner, "run_claude", lambda *a, **k: started.append(a))

    assert runner.do_run(False) == code

    assert any(x.startswith(line) for x in _lines(tmp_paths))
    assert started == []


@posix
def test_sigterm_ends_with_143_and_the_end_line(service):
    tmp_paths, stand_in = service
    stand_in.write_text("#!/bin/sh\nkill -TERM $PPID\nsleep 2\n", encoding="utf-8")

    with pytest.raises(SystemExit) as stopped:
        runner.do_run(False)

    assert stopped.value.code == 143
    assert _lines(tmp_paths)[-1] == "run ended with code 143"


@posix
def test_time_asleep_counts_toward_the_limit(tmp_path):
    # The clock jumps as CLOCK_BOOTTIME does over a sleep.
    times = iter([0.0, claude.RUN_LIMIT_S + 1])
    log = tmp_path / "a.log"

    code = claude.run_claude(
        ["sleep", "30"], tmp_path, dict(os.environ), log, clock=lambda: next(times)
    )

    assert code == 124
    assert "killing claude" in log.read_text()


@posix
def test_the_log_says_it_is_checking_before_github_answers(tmp_paths, monkeypatch):
    seen = []
    monkeypatch.setattr(runner, "may_run", lambda *_: None)
    monkeypatch.setattr(runner, "past_list_words", lambda _r: seen.extend(_lines(tmp_paths)) or "x")
    monkeypatch.setattr(runner, "_checked_run", lambda *_: 0)
    monkeypatch.setattr(signal, "signal", lambda *_: None)

    assert runner.do_run(True) == 0

    assert seen == ["Checking past applications"]


def test_by_hand_it_only_asks_systemd(tmp_paths, monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(runner, "CGROUP_PATH", tmp_paths / "no-cgroup")
    monkeypatch.setattr(runner, "may_run", lambda *_: None)
    monkeypatch.setattr(runner, "service_is_running", lambda: False)
    monkeypatch.setattr(runner, "start_task", lambda: calls.append("start"))
    monkeypatch.setattr(runner, "run_claude", lambda *a, **k: calls.append("claude"))

    assert runner.do_run(False) == 0

    assert calls == ["start"]
    assert capsys.readouterr().out == "started\n"
    assert not (tmp_paths / "logs").exists()
    assert status.read_status("win32")[1]["going"] is False
