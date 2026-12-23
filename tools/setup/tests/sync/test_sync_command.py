"""`setup sync`: syncs and marks a free venv, changes nothing when files are held and says
who holds them with the steps to free them. A fake uv and a fake process table stand in for
the real ones, so nothing here touches a real venv or process."""

import hashlib
from pathlib import Path

import pytest

from signal_setup.sync import command, marker, targets

LOCK = b"lock"
HELD_OUTPUT = "error: failed to remove file: The process cannot access (os error 32)"


def make_root(tmp_path: Path) -> Path:
    """A checkout with five tool projects and the two packages that have a venv."""
    for folder in ("tools/mail", "tools/trading-desk", "tools/console", "tools/sessions",
                   "tools/setup", "packages/mcpshim", "packages/confirm"):  # fmt: skip
        project = tmp_path / folder
        (project / ".venv").mkdir(parents=True)
        (project / "pyproject.toml").write_text("")
        (project / "uv.lock").write_bytes(LOCK)
    return tmp_path


def proc(pid: int, ppid: int, name: str, exe: str = "", cmd: str = "") -> dict:
    return {"pid": pid, "ppid": ppid, "name": name, "exe": exe, "cmd": cmd}


def venv_exe(root: Path, project: str) -> str:
    return str(root / project / ".venv" / "Scripts" / "python.exe")


def run(root, name, processes=(), exit_code=0, output="", tasks=frozenset(), everything=False):
    """Run the command with fakes; (exit code, uv calls, printed text)."""
    calls, said = [], []

    def fake_uv(_root, argv):
        calls.append(argv)
        return exit_code, output

    deps = command.Deps(fake_uv, lambda: list(processes), lambda _root: tasks, said.append)
    code = command.run_sync(root, name, everything, deps)
    return code, calls, "\n".join(said)


def test_a_free_venv_syncs_and_gets_its_marker(tmp_path):
    root = make_root(tmp_path)

    code, calls, said = run(root, "mail")

    assert code == 0 and "mail: synced" in said
    assert calls[0][:2] == ["uv", "sync"] and "--frozen" in calls[0]
    marker_file = root / "tools" / "mail" / marker.MARKER_RELATIVE
    assert marker_file.read_text() == hashlib.sha256(LOCK).hexdigest()


def _sessions_agent(root):
    # mail's MCP server, under claude, under the sessions daemon's python
    return [
        proc(1, 0, "python.exe", venv_exe(root, "tools/sessions")),
        proc(2, 1, "claude.exe", "C:/claude.exe"),
        proc(3, 2, "python.exe", venv_exe(root, "tools/mail"), "python mail mcp"),
    ]


def _sessions_agent_with_console(root):
    return _sessions_agent(root) + _console(root)


def _editor_session(root):
    return [
        proc(1, 0, "Code.exe", "C:/Code.exe"),
        proc(2, 1, "claude.exe", "C:/claude.exe"),
        proc(3, 2, "python.exe", venv_exe(root, "tools/mail"), "python mail mcp"),
    ]


def _own_daemon(root):
    return [
        proc(1, 0, "svchost.exe", "C:/svchost.exe"),
        proc(4, 1, "python.exe", venv_exe(root, "tools/trading-desk"), "python desk serve"),
    ]


def _console(root):
    return [proc(5, 0, "python.exe", venv_exe(root, "tools/console"), "python console serve")]


@pytest.mark.parametrize(
    ("name", "rows", "tasks", "wanted", "unwanted"),
    [
        ("mail", _sessions_agent, frozenset(),
         ["Signal's", "`sessions shutdown`", "`setup sync mail` again"],
         ["not Signal's", "console"]),
        ("mail", _sessions_agent_with_console, frozenset(),
         ["end the console (pid 5)", "`sessions shutdown`", "`console open`"],
         ["autostart console"]),
        ("mail", _sessions_agent_with_console, frozenset({"console"}),
         ["`setup autostart console off --stop`", "`setup autostart console on --start`"],
         ["end the console", "`console open`"]),
        ("mail", lambda root: _editor_session(root) + _console(root), frozenset(),
         ["not Signal's", "close the session that runs pid 3"], ["sessions shutdown", "console"]),
        ("trading-desk", _own_daemon, frozenset({"trading-desk"}),
         ["`setup autostart trading-desk off --stop`",
          "`setup autostart trading-desk on --start`"], ["not Signal's"]),
        ("console", _console, frozenset(),
         ["end the console (pid 5)", "`console open`"], ["autostart"]),
    ],
    ids=[
        "sessions agent, console down",
        "sessions agent, console running without a task",
        "sessions agent, console task enabled",
        "editor session",
        "tool daemon",
        "console without a task",
    ],
)  # fmt: skip
def test_a_held_venv_changes_nothing_and_lists_holders_and_steps(
    tmp_path, name, rows, tasks, wanted, unwanted
):
    root = make_root(tmp_path)

    code, calls, said = run(root, name, rows(root), 1, HELD_OUTPUT, tasks)

    assert code == 1 and "nothing was changed" in said
    assert len(calls) == 1  # no stop, no retry
    assert not (root / "tools" / name / marker.MARKER_RELATIVE).exists()
    for text in wanted:
        assert text in said
    for text in unwanted:
        assert text not in said


def test_setup_is_skipped_and_all_covers_the_packages(tmp_path):
    root = make_root(tmp_path)

    code, calls, said = run(root, None, everything=True)

    synced = {Path(argv[argv.index("--project") + 1]).name for argv in calls}
    assert code == 0 and targets.SKIP_SETUP_LINE in said
    assert synced == {"mail", "trading-desk", "console", "sessions", "mcpshim", "confirm"}
    assert run(root, "setup")[1] == []
