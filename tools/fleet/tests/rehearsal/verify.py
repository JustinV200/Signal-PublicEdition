"""What a side of the rehearsal holds, and how two such lists differ.

`python3 verify.py list <out.json>` records every file's hash and mode, and each repository's
refs and stashes. `python3 verify.py compare <before.json> <after.json>` prints what was lost or
changed, with the old PC's paths mapped to the new one's.
"""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
SKIP = {".git", ".venv", "__pycache__", "node_modules", ".ruff_cache", ".pytest_cache"}


def signal_root() -> Path:
    return next(p for p in (HOME / "code/Signal", HOME / "projects/Signal") if p.is_dir())


def files(label: str, root: Path) -> dict:
    found = {}
    for folder, folders, names in os.walk(root):
        folders[:] = [name for name in folders if name not in SKIP]
        for name in names:
            path = Path(folder) / name
            if path.is_symlink() or not path.is_file():
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            found[f"{label}/{path.relative_to(root).as_posix()}"] = [
                digest,
                oct(path.stat().st_mode & 0o777),
            ]
    return found


def git(folder: Path, *args: str) -> str:
    done = subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True)
    return done.stdout.strip() if done.returncode == 0 else f"failed: {done.stderr.strip()}"


def listing() -> dict:
    root = signal_root()
    parent = root.parent
    found = files("signal", root) | files("claude", HOME / ".claude")
    found |= files("keyforge", HOME / ".local/share/keyforge")
    repos = {}
    for name in ("Signal", "projA", "projA-side", "projB"):
        folder = parent / name
        if not folder.is_dir():
            continue
        if name != "Signal":
            found |= files(name, folder)
        repos[name] = {
            "head": git(folder, "rev-parse", "HEAD"),
            "status": git(folder, "status", "--porcelain"),
            "branches": git(
                folder, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"
            ),  # fmt: skip
            "stashes": git(folder, "stash", "list", "--format=%H %gs"),
            "fsck": git(folder, "fsck", "--no-progress", "--connectivity-only"),
            "remotes": git(folder, "remote", "-v"),
        }
    return {"files": found, "repos": repos}


def compare(before: dict, after: dict) -> None:
    lost = [name for name in before["files"] if name not in after["files"]]
    changed = [
        name
        for name, (digest, _) in before["files"].items()
        if name in after["files"] and after["files"][name][0] != digest
    ]
    modes = [
        f"{name} {mode} -> {after['files'][name][1]}"
        for name, (_, mode) in before["files"].items()
        if name in after["files"] and after["files"][name][1] != mode
    ]
    for title, names in (("not there", lost), ("different", changed), ("mode changed", modes)):
        print(f"{title}: {len(names)}")
        for name in names[:40]:
            print(f"  {name}")
    for repo, was in before["repos"].items():
        now = after["repos"].get(repo, {})
        for key, value in was.items():
            if now.get(key) != value:
                print(f"{repo} {key}:\n  was {value!r}\n  now {now.get(key)!r}")


if __name__ == "__main__":
    if sys.argv[1] == "list":
        Path(sys.argv[2]).write_text(json.dumps(listing()))
    else:
        compare(*(json.loads(Path(name).read_text()) for name in sys.argv[2:4]))
