"""The ways back after a lost PC or a damaged copy, with the real restic."""

import json
import os
import shutil
import sqlite3
import stat
import subprocess
from argparse import Namespace

import pytest
from support.pc import write
from support.proton import FAKE, use_fake_proton

from signal_backup import engine
from signal_backup.config import load_settings
from signal_backup.engine import Restic
from signal_backup.errors import BackupError, TargetError, WrongKey
from signal_backup.key import format_key, read_key
from signal_backup.parts import pc, pc_id
from signal_backup.restore import Options, run_restore, source
from signal_backup.restore.place import long_path
from signal_backup.run import RunDeps, configured_target, deps, local_now, run_backup
from signal_backup.run.admin import report, setup
from signal_backup.target import open_target

pytestmark = pytest.mark.needs_restic


def _quiet(line):
    pass


def _rot(path):
    path.chmod(stat.S_IWRITE | stat.S_IREAD)
    data = bytearray(path.read_bytes())
    data[len(data) // 2] ^= 0xFF
    path.write_bytes(bytes(data))


def _listing(folder):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*"))


def _new_pc_engines(monkeypatch, restic_binary):
    """Nothing is installed until asked for; the Proton CLI is the fake one."""

    def install(paths, name):
        return FAKE if name == "proton-drive" else restic_binary

    def where(paths, name):
        return FAKE if name == "proton-drive" else engine.program_path(paths, name)

    for module in (source, report, setup, deps):
        monkeypatch.setattr(module, "install_engine", install)
    monkeypatch.setattr(source, "program_path", engine.program_path)
    monkeypatch.setattr(deps, "program_path", where)
    monkeypatch.setattr(setup, "open_restic", lambda p: Restic(restic_binary, p.repo, p.key_file))


@pytest.mark.parametrize("has_state", [True, False], ids=["set-up", "no-state"])
@pytest.mark.parametrize("kind", ["folder", "proton"])
def test_new_pc(world, monkeypatch, tmp_path, capsys, restic_binary, kind, has_state):
    paths = world.paths
    top = tmp_path / "drive" / "signal-backup"
    where = str(tmp_path / "drive")
    if kind == "proton":
        top = use_fake_proton(monkeypatch, tmp_path) / "my-files" / "signal-backup"
        where = "/my-files"
        write(paths.settings_file, f"[target]\nkind = 'proton'\npath = '{where}'\n")
        world.target = open_target(kind, where, pc_id(paths.home), FAKE)
        world.target.prepare("old-pc")
    assert world.run().result == "good"
    old = pc_id(paths.home)
    before = _listing(top / old)
    copy = write(tmp_path / "my copy.txt", paths.key_file.read_text(encoding="ascii"))

    monkeypatch.setattr(pc, "_read_machine_id", lambda: "another-machine")
    shutil.rmtree(paths.state_dir)
    _new_pc_engines(monkeypatch, restic_binary)
    if has_state:
        setup.init(paths, Namespace())
        setup.set_target(paths, Namespace(kind=kind, path=where))
        capsys.readouterr()

    report.snapshots(paths, Namespace(source="target", pc=None, key_file=str(copy)))
    assert "nightly" in capsys.readouterr().out
    run_restore(paths, Options(from_target=True, key_file=str(copy)), say=_quiet)
    [out] = paths.restored_dir.iterdir()
    assert (out / "signal" / "life" / "notes.md").read_text("utf-8") == "first"

    if has_state:  # the new PC's own backups go to its own folder
        settings = load_settings(paths)
        mine = configured_target(paths, settings)
        restic = Restic(restic_binary, paths.repo, paths.key_file)
        made = run_backup(RunDeps(paths, settings, restic, mine, local_now), False)
        assert made.result == "good"
        assert mine.list("snapshots") and pc_id(paths.home) != old

        # Its own backup is picked now, and it has to say how to get the old one.
        again = f"--from target --pc {old}"
        with pytest.raises(WrongKey, match=again):
            run_restore(paths, Options(from_target=True, key_file=str(copy)), say=_quiet)
        said = []
        run_restore(paths, Options(from_target=True, dry_run=True), say=said.append)
        assert any(f"restore {again}" in line for line in said)
        capsys.readouterr()
        report.snapshots(paths, Namespace(source="target", pc=None, key_file=None))
        assert f"snapshots {again}" in capsys.readouterr().out
    assert _listing(top / old) == before


def _git(folder, *args):
    command = ["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args]
    subprocess.run(command, check=True, capture_output=True)


def _restic(binary, repo, key, *args):
    env = {**os.environ, "RESTIC_PASSWORD": key}
    command = [str(binary), "--no-cache", "-r", str(repo), *args]
    return subprocess.run(command, env=env, capture_output=True, text=True, check=False)


def test_the_instructions_on_the_target_work_by_hand(world, tmp_path, restic_binary):
    paths = world.paths
    write(paths.repo_root / ".gitignore", "tools/backup/.state/\ntools/backup/backup.toml\n")
    _git(paths.repo_root, "init", "-q")
    _git(paths.repo_root, "add", ".gitignore")
    _git(paths.repo_root, "commit", "-q", "-m", "unpushed")
    write(paths.repo_root / ".gitignore", "tools/backup/.state/\ntools/backup/backup.toml\n#\n")
    _git(paths.repo_root, "stash", "push", "-q", "-m", "half done")
    database = sqlite3.connect(paths.home / ".claude" / "data.db")
    database.execute("create table kept (word text)")
    database.execute("insert into kept values ('here')")
    database.commit()
    database.close()
    assert world.run().result == "good"

    folder = tmp_path / "drive" / "signal-backup" / pc_id(paths.home)
    words = " ".join((folder / "HOW-TO-RESTORE.txt").read_text("utf-8").split())
    for said in (
        "without spaces or dashes, in capitals",
        "tagged `nightly`",
        "tools/backup/.state/staging",
        "staging/db/<part>/",
        "staging/git/<repo>.bundle",
        "no remote, or it was a folder on the lost PC, run `git init <new folder>`",
    ):
        assert said in words
    told = []
    run_restore(paths, Options(), say=told.append)
    assert any("run `git init <new folder>`" in line for line in told)
    shown = format_key(read_key(paths))  # as `key show` prints it
    typed = shown.replace(" ", "").replace("-", "").upper()
    copy = shutil.copytree(folder, tmp_path / "copy")
    for file in list((copy / "data").iterdir()):
        (copy / "data" / file.name[:2]).mkdir(exist_ok=True)
        file.rename(copy / "data" / file.name[:2] / file.name)

    assert _restic(restic_binary, copy, shown, "snapshots").returncode != 0
    listed = _restic(restic_binary, copy, typed, "snapshots", "--json")
    nightly = [s for s in json.loads(listed.stdout) if "nightly" in s["tags"]]
    out = tmp_path / "by hand"
    done = _restic(restic_binary, copy, typed, "restore", nightly[-1]["id"], "--target", str(out))
    errors = [line for line in done.stderr.splitlines() if line.startswith("ignoring error")]
    assert all("restore timestamp" in line for line in errors), done.stderr
    assert done.returncode == 0 or (errors and "failed to restore timestamp" in words), done.stderr

    [staging] = [p for p in out.rglob("staging") if p.parent.name == ".state"]
    # Under the full old path this is too long for SQLite on Windows.
    [found] = long_path(staging / "db").rglob("data.db")
    database = sqlite3.connect(shutil.copyfile(found, tmp_path / "kept.db"))
    assert database.execute("select word from kept").fetchone() == ("here",)
    database.close()
    [bundle] = (staging / "git").glob("*.bundle")
    assert json.loads(bundle.with_suffix(".json").read_text("utf-8"))["remote_url"] == ""
    new = tmp_path / "new folder"
    _git(tmp_path, "init", "-q", str(new))
    _git(new, "fetch", "-q", str(bundle), "refs/*:refs/restored/*")
    log = ["git", "-C", str(new), "log", "--all", "--format=%s"]
    subjects = subprocess.run(log, check=True, capture_output=True, text=True).stdout
    assert "unpushed" in subjects and "half done" in subjects


def test_a_rotted_file_on_the_target_points_to_the_instructions(world, tmp_path):
    assert world.run().result == "good"
    folder = tmp_path / "drive" / "signal-backup" / pc_id(world.paths.home)
    _rot(next((folder / "data").iterdir()))

    with pytest.raises(TargetError, match="HOW-TO-RESTORE"):
        run_restore(world.paths, Options(from_target=True), say=_quiet)


def test_a_damaged_local_pack_suggests_the_target(world):
    assert world.run().result == "good"
    for file in (world.paths.repo / "data").rglob("*"):
        if file.is_file():
            _rot(file)

    with pytest.raises(BackupError, match="--from target"):
        run_restore(world.paths, Options(), say=_quiet)
