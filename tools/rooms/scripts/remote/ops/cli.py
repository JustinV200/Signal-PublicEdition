"""Agent ops that start programs: the two CLIs, git clones and a free port."""

import json
import os
import subprocess
from collections.abc import Mapping
from pathlib import Path

from fakes.wip_repos import Clone, git, make_clone
from sessions_commands import cli_command, free_port

from remote.ops.files import Root
from signal_rooms.paths import REPO_ROOT

CLONE_METHODS = ("git", "write", "commit_all", "state")


def cli_ops(root: Root) -> dict:
    """The program ops by name."""
    clones: dict[Path, Clone] = {}

    def cli(env: Mapping[str, str], program: str, words: list[str], data: bytes, timeout_s: float):
        done = subprocess.run(
            cli_command(program, *words),
            env={**os.environ, **env},
            cwd=REPO_ROOT,
            input=data,
            capture_output=True,
            timeout=timeout_s,
            check=False,
        )
        out, err = (raw.decode("utf-8", "replace") for raw in (done.stdout, done.stderr))
        return {"code": done.returncode, "out": out, "err": err}

    def clone_here(cluster_dir: Path, files: Mapping[str, bytes], name: str, url: str) -> Path:
        """Recreate the host's bare remote from its files and clone it."""
        base = root.inside(cluster_dir) / "git"
        remote = base / f"{name}-remote.git"
        for relative, data in files.items():
            target = root.inside(remote / relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        # git needs these even when the copy had no file under them.
        for folder in ("refs/heads", "refs/tags", "objects"):
            (remote / folder).mkdir(parents=True, exist_ok=True)
        clone = make_clone(base, remote, name)
        git(clone.path, "remote", "set-url", "origin", url)
        clones[clone.path] = clone
        return clone.path

    def on_clone(path: Path, method: str, args: list):
        if method not in CLONE_METHODS:
            raise ValueError(f"no clone method {method}")
        value = getattr(clones[path], method)(*args)
        return json.dumps(value) if method == "state" else value

    return {"cli": cli, "make_clone": clone_here, "clone": on_clone, "free_port": free_port}
