"""`--in-place` only adds, and refuses while a tool runs; a dry run writes nothing."""

import os
import subprocess
import sys

import pytest
from support.pc import tree, write

from signal_backup.errors import RestoreRefused
from signal_backup.restore import Options, run_restore, running


def _quiet(line):
    pass


def _state(pc):
    """Every file of the made-up PC that a restore must not touch."""
    paths = pc.paths
    live = tree(paths.repo_root) | tree(paths.home)
    return {name: data for name, data in live.items() if "tools/backup/.state" not in name}


def test_in_place_only_adds(pc):
    pc.run()
    life = pc.paths.repo_root / "life"
    (life / "notes.md").unlink()
    write(life / "plan.md", "changed since")
    write(life / "new.md", "new since")
    (pc.paths.home / ".claude.json").unlink()

    assert run_restore(pc.paths, Options(in_place=True), say=_quiet) == 0

    assert (life / "notes.md").read_text(encoding="utf-8") == "notes"
    assert (life / "plan.md").read_text(encoding="utf-8") == "changed since"
    assert (life / "new.md").read_text(encoding="utf-8") == "new since"
    assert (pc.paths.home / ".claude.json").read_text(encoding="utf-8") == "{}"
    assert not list(life.glob("*.restoring"))


@pytest.mark.parametrize("when", ["at the start", "before the first write", "no list"])
def test_in_place_refuses_while_a_tool_runs(pc, monkeypatch, when):
    pc.run()
    note = pc.paths.repo_root / "life" / "notes.md"
    note.unlink()
    program = pc.paths.repo_root / "tools" / "console" / ".venv" / "bin" / "python"
    calls = []

    def processes():
        calls.append(1)
        if when == "no list":
            raise OSError("no /proc")
        ours = (os.getpid(), 0, str(program))  # our own process is never counted
        other = (os.getpid() + 1, 0, str(program))
        return [ours] if when == "before the first write" and len(calls) == 1 else [ours, other]

    monkeypatch.setattr(running, "list_processes", processes)

    with pytest.raises(RestoreRefused, match="console|couldn't list"):
        run_restore(pc.paths, Options(in_place=True), say=_quiet)

    assert not note.exists()


def test_the_real_process_list_sees_a_program_in_a_tools_venv(tmp_path):
    venv = tmp_path / "tools" / "demo" / ".venv"
    subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], check=True)
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    child = subprocess.Popen(
        [str(python), "-c", "import sys; print(); sys.stdout.flush(); sys.stdin.read()"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    try:
        child.stdout.readline()
        with pytest.raises(RestoreRefused, match="demo"):
            running.refuse_if_tools_run(tmp_path)
    finally:
        child.communicate(timeout=30)


def test_runtime_files_are_never_added(pc):
    state = pc.paths.repo_root / "tools" / "console" / ".state"
    runtime = ["daemon.json", "sidecar.json", "token", "write-token", "x.pid", "run-requests/1"]
    for name in runtime:
        write(state / name)
    write(state / "history.json")
    write(pc.paths.repo_root / "tools" / "rcs" / ".cache" / "sync.pid")
    pc.run()
    for name in [*runtime, "history.json"]:
        (state / name).unlink()

    run_restore(pc.paths, Options(in_place=True), say=_quiet)

    assert set(tree(state)) == {"history.json"}


def test_database_beside_a_wal_is_not_added(pc):
    # Under life/ and at rest, so it's backed up as it is.
    database = write(pc.paths.repo_root / "life" / "old.db", "SQLite format 3\x00old")
    other = write(pc.paths.repo_root / "life" / "gone.db", "SQLite format 3\x00gone")
    pc.run()
    database.unlink()
    other.unlink()
    wal = write(database.with_name("old.db-wal"), "a newer database's log")

    run_restore(pc.paths, Options(in_place=True), say=_quiet)

    assert not database.exists() and other.exists()
    assert wal.read_text(encoding="utf-8") == "a newer database's log"


def test_restored_folder_is_private(pc):
    pc.run()

    run_restore(pc.paths, Options(), say=_quiet)

    folder = pc.paths.restored_dir
    if os.name != "nt":
        assert folder.stat().st_mode & 0o077 == 0
        return
    acl = subprocess.run(["icacls", str(folder)], capture_output=True, text=True).stdout
    entries = [line for line in acl.splitlines() if ":(" in line]
    assert len(entries) == 1 and os.environ["USERNAME"].casefold() in entries[0].casefold()


@pytest.mark.parametrize("in_place", [False, True])
def test_dry_run_writes_nothing(pc, in_place):
    pc.run()
    (pc.paths.repo_root / "life" / "notes.md").unlink()
    before = _state(pc)
    said = []

    run_restore(pc.paths, Options(in_place=in_place, dry_run=True), say=said.append)

    assert _state(pc) == before
    assert not pc.paths.restored_dir.exists()
    [signal] = [line for line in said if line.startswith("signal:")]
    assert ("signal: 1 files" in signal and "already there" in signal) == in_place


def test_path_cannot_reach_past_the_rooms_rules(pc):
    write(pc.rooms_state / "identity.json", "my identity")
    pc.run()

    path = "tools/rooms/.state/identity.json"
    run_restore(pc.paths, Options(parts=("signal",), path=path), say=_quiet)

    [out] = pc.paths.restored_dir.iterdir()
    assert tree(out) == {}
    with pytest.raises(RestoreRefused):
        run_restore(pc.paths, Options(path="../x"), say=_quiet)
