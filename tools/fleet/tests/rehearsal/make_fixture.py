"""Builds one side of the rehearsal in a throwaway Linux user's home, with made-up data.

`python3 make_fixture.py old <repo.tar> <sidecar>` or `... new <signal.bundle> <sidecar>`.
Runs only for a user whose name starts with "fleet". See README.md.
"""

import getpass
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
PORT = 18480
SIDE = {
    "old": {"name": "oldbox", "peer": "newbox", "root": HOME / "code" / "Signal",
            "sessions": 38766, "console": 38790},
    "new": {"name": "newbox", "peer": "oldbox", "root": HOME / "projects" / "Signal",
            "sessions": 48766, "console": 48790},
}  # fmt: skip
TOOLS = ("fleet", "setup", "sessions", "rooms", "scheduler", "backup", "calendar", "vault",
         "jobhunt", "keyforge")  # fmt: skip
UNITS = ("sessions", "scheduler", "rooms", "calendar-sync")
# Stand-ins for two tools: jobhunt's `status` isn't landed, and KeyForge would fetch torch.
STAND_INS = {
    "jobhunt": "print('{\"going\": false}')",
    "keyforge": "import json, pathlib\n"
    "base = pathlib.Path.home() / '.local/share/keyforge'\n"
    "print(json.dumps({'model_dir': str(base / 'Model'), 'users_dir': str(base / 'users')}))",
}


def sh(*argv, cwd=None, check=True) -> None:
    subprocess.run([str(a) for a in argv], cwd=cwd, check=check)


def put(path: Path, data: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data.encode() if isinstance(data, str) else data)


def git(folder: Path, *args: str) -> None:
    sh("git", "-C", folder, *args)


def stand_in(root: Path, tool: str, code: str) -> None:
    folder = root / "tools" / tool
    shutil.rmtree(folder)
    module = f"stand_in_{tool}"
    body = "".join(f"    {line}\n" for line in code.split("\n"))
    put(folder / "src" / module / "__init__.py", f"def main():\n{body}")
    put(
        folder / "pyproject.toml",
        f'[project]\nname = "signal-{tool}"\nversion = "0.0.0"\nrequires-python = "==3.12.*"\n'
        f'[project.scripts]\n{tool} = "{module}:main"\n'
        '[build-system]\nrequires = ["uv_build==0.12.15"]\nbuild-backend = "uv_build"\n'
        f'[tool.uv.build-backend]\nmodule-name = "{module}"\n',
    )
    sh("uv", "lock", "-q", cwd=folder)


def checkout_old(root: Path, tar: str) -> None:
    root.mkdir(parents=True)
    sh("tar", "-xf", tar, "-C", root)
    for tool, code in STAND_INS.items():
        stand_in(root, tool, code)
    git(root, "init", "-q", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "Signal as of the rehearsal")
    git(root, "bundle", "create", HOME / "signal.bundle", "main")


def checkout_new(root: Path, bundle: str) -> None:
    root.parent.mkdir(parents=True)
    sh("git", "clone", "-q", "-b", "main", bundle, root)
    git(root, "remote", "set-head", "origin", "main")


def common(side: dict, sidecar: str) -> None:
    root = side["root"]
    bin_dir = root / "tools" / "rooms" / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(sidecar, bin_dir / "signal-iroh-sidecar")
    (bin_dir / "signal-iroh-sidecar").chmod(0o755)
    progress = {"chosen": [], "answers": {"port": str(side["console"])}, "tools": {}}
    put(root / ".setup" / "progress.json", json.dumps(progress))
    for tool in TOOLS:
        sh("uv", "sync", "-q", "--project", f"tools/{tool}", "--frozen", cwd=root)
    sh("uv", "sync", "-q", "--project", "packages/confirm", "--frozen", cwd=root, check=False)
    # The unit reads no .env, and this VM's own sessions daemon has the default port.
    put(
        HOME / ".config" / "systemd" / "user" / "signal-sessions.service.d" / "port.conf",
        f"[Service]\nEnvironment=SESSIONS_DAEMON_PORT={side['sessions']}\n",
    )
    for unit in UNITS:
        sh("uv", "run", "--project", "tools/setup", "--frozen", "--no-sync", "python", "-m",
           "signal_setup.autostart.install_unit", unit, cwd=root)  # fmt: skip


def old_data(root: Path) -> None:
    env = (
        "SESSIONS_DAEMON_PORT=38766\nAPI_KEY=made-up-key-123\n"
        f"SOME_DIR={root}/life\nSESSIONS_REPO_ROOTS={root.parent}\n"
    )
    put(root / ".env", env.replace("\n", "\r\n"))
    put(root / "life" / "private-note.md", "made up\n")
    put(root / "life" / "areas" / "job-search" / "applications.csv", "company,role\nAcme,QA\n")
    put(root / "tools" / "brief" / ".state" / "big.bin", os.urandom(200 * 1024 * 1024))
    put(
        root / "tools" / "calendar" / ".state" / "calendar.toml",
        "# the old PC's\nrefresh_minutes = 10\n",
    )
    accounts = {
        "jobs.example.com": {"status": "created"},
        "half.example.net": {"status": "pending"},
    }
    put(root / "tools" / "jobhunt" / ".state" / "accounts.json", json.dumps(accounts))
    wal = (
        "import os, sqlite3, sys\n"
        "db = sqlite3.connect(sys.argv[1], isolation_level=None)\n"
        "db.execute('PRAGMA journal_mode=WAL'); db.execute('PRAGMA wal_autocheckpoint=0')\n"
        "db.execute('CREATE TABLE t(x)')\n"
        "db.executemany('INSERT INTO t VALUES (?)', [(n,) for n in range(1000)])\n"
        "os._exit(0)\n"
    )
    database = root / "tools" / "brief" / ".state" / "made-up.db"
    sh("python3", "-c", wal, database)
    model = HOME / ".local" / "share" / "keyforge"
    put(model / "Model" / "best_model.pt", os.urandom(3 * 1024 * 1024))
    put(model / "Model" / "cont_stats.json", "{}")
    put(model / "users" / "someone" / "adapter.pt", os.urandom(1024))
    project = str(root).replace("/", "-").replace(".", "-")
    put(HOME / ".claude" / "projects" / project / "memory" / "MEMORY.md", "- made up\n")
    put(HOME / ".claude" / "settings.json", "{}")
    put(HOME / ".claude.json", "{}")


def old_repos(parent: Path) -> None:
    one = parent / "projA"
    one.mkdir()
    git(one, "init", "-q", "-b", "main")
    put(one / "a.txt", "one\n")
    put(one / ".gitignore", "ignored.bin\n.scratch/\n")
    git(one, "add", "-A")
    git(one, "commit", "-q", "-m", "one")
    put(one / "a.txt", "stashed\n")
    git(one, "stash", "push", "-q", "-m", "half an idea")
    git(one, "worktree", "add", "-q", "-b", "side", str(parent / "projA-side"))
    put(parent / "projA-side" / "side.txt", "loose in a worktree\n")
    put(parent / "projA-side" / ".scratch" / "notes.md", "scratch\n")
    put(one / "a.txt", "dirty\n")
    put(one / "staged.txt", "staged\n")
    git(one, "add", "staged.txt")
    put(one / "new.txt", "untracked\n")
    put(one / "ignored.bin", os.urandom(4096))
    two = parent / "projB"
    two.mkdir()
    git(two, "init", "-q", "-b", "trunk")
    for n in range(3):
        put(two / f"{n}.py", f"print({n})\n")
        git(two, "add", "-A")
        git(two, "commit", "-q", "-m", f"commit {n}")
    git(two, "remote", "add", "origin", "https://user:made-up-pw@example.com/b.git")
    put(parent / "not-a-repo" / "photo.bin", os.urandom(1024 * 1024))


def rooms_identity(root: Path) -> None:
    sh("uv", "run", "--project", "tools/rooms", "--frozen", "--no-sync", "rooms", "identity",
       "init", "--name", "Rehearsal", "--machine", "oldbox", cwd=root)  # fmt: skip
    code = (
        "from signal_rooms.log.recovery import NewRecovery\n"
        "from signal_rooms.member_relay import load_or_create_cert\n"
        "from signal_rooms.membership.recovery_file import seal_code\n"
        "from signal_rooms.paths import state_dir\n"
        "fresh = NewRecovery('MADE-UP-CODE', {'public_key': 'cd' * 32})\n"
        "seal_code(state_dir(), 'ab' * 32, fresh)\n"
        "load_or_create_cert(state_dir())\n"
    )
    sh("uv", "run", "--project", "tools/rooms", "--frozen", "--no-sync", "python", "-c", code,
       cwd=root)  # fmt: skip


def extra_unit() -> None:
    put(
        HOME / ".config" / "systemd" / "user" / "signal-extra.service",
        "[Unit]\nDescription=not one of setup's\n[Service]\nExecStart=/usr/bin/sleep infinity\n"
        "[Install]\nWantedBy=default.target\n",
    )
    sh("systemctl", "--user", "daemon-reload")


def systemctl(*args: str) -> None:
    sh("systemctl", "--user", *args, check=False)


def main(role: str, source: str, sidecar: str) -> None:
    if not getpass.getuser().startswith("fleet"):
        raise SystemExit("refused: only for the rehearsal's throwaway user")
    side = SIDE[role]
    root = side["root"]
    put(HOME / ".gitconfig", "[user]\n\tname = Rehearsal\n\temail = r@example.com\n")
    marker = {"role": role, "name": side["name"], "peer": side["peer"], "port": PORT}
    marker["sessions"] = side["sessions"]
    put(HOME / "fleet-rehearsal", json.dumps(marker))
    (checkout_old if role == "old" else checkout_new)(root, source)
    common(side, sidecar)
    if role == "old":
        old_data(root)
        old_repos(root.parent)
        rooms_identity(root)
        extra_unit()
        for unit in ("signal-sessions.service", "signal-scheduler.service",
                     "signal-rooms.service", "signal-calendar-sync.timer",
                     "signal-extra.service"):  # fmt: skip
            systemctl("enable", "--now", unit)
    else:
        put(root / ".env", "SESSIONS_DAEMON_PORT=48766\n")
        put(
            root / "tools" / "calendar" / ".state" / "calendar.toml",
            "# this PC's own\nrefresh_minutes = 30\n",
        )
        for unit in ("signal-scheduler.service", "signal-rooms.service",
                     "signal-calendar-sync.timer"):  # fmt: skip
            systemctl("disable", "--now", unit)
        systemctl("enable", "--now", "signal-sessions.service")


if __name__ == "__main__":
    main(*sys.argv[1:4])
