"""What the scenarios do to an install's files, keys and clones, on whichever PC it lives.

Each function has the signature of the product or test helper it stands in for and calls that
helper when the install is local, so local runs behave as before.
"""

import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from types import SimpleNamespace
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests"))

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402
from fakes import sync_room, wip_repos  # noqa: E402
from msg_echo import link_of  # noqa: E402
from sessions_commands import cli_command  # noqa: E402
from sessions_commands import free_port as local_free_port  # noqa: E402

from remote.path import RemotePath  # noqa: E402
from signal_rooms import identity, owner_only, store  # noqa: E402
from signal_rooms.code.ask import tree  # noqa: E402

# Both PCs' clones are pointed at this one address, so they get the same repo id.
SHARED_REMOTE_URL = "https://proof.invalid/{name}/remote.git"


def is_remote(path: Any) -> bool:
    """True for a path on the other PC."""
    return isinstance(path, RemotePath)


def load_identity(state_dir: Any) -> Any:
    """The install's identity (a remote one carries only the key and the two public ids)."""
    if not is_remote(state_dir):
        return identity.load_identity(state_dir)
    keys = state_dir.pipe.call("identity", state_dir)
    return SimpleNamespace(
        identity_key=Ed25519PrivateKey.from_private_bytes(keys["seed"]),
        identity_public_key=keys["public"],
        endpoint_id=keys["endpoint"],
    )


def public_keys(state_dir: Any) -> tuple[str, str]:
    """(identity public key, endpoint id)."""
    if not is_remote(state_dir):
        return identity.public_keys(state_dir)
    return tuple(state_dir.pipe.call("public_keys", state_dir))


def get_room(state_dir: Any, room: str) -> Any:
    """The install's index entry for `room`, or None."""
    if not is_remote(state_dir):
        return store.get_room(state_dir, room)
    entry = state_dir.pipe.call("get_room", state_dir, room)
    return store.RoomEntry(**entry) if entry else None


def room_folder(install: Any, room: str) -> Any:
    """The install's room folder, as a path on its own PC."""
    return path_on(install, get_room(install.state_dir, room).folder)


def path_on(install: Any, text: str) -> Any:
    """`text` as a path on the install's PC."""
    state = install.state_dir
    return state.pipe.path(text) if is_remote(state) else Path(text)


def read_text(path: Any) -> str:
    """A room file's text."""
    return path.read_text() if is_remote(path) else owner_only.read_text(path)


def register(state_dir: Any, home: Any, log: Any, records: list[dict]) -> None:
    """Write a fake room's records on the install and add it to the index."""
    if not is_remote(state_dir):
        sync_room.register(state_dir, home, log, records)
        return
    room = {"name": log.name, "room": log.room, "now": log.now}
    state_dir.pipe.call("register", state_dir, home, room, records)


def folder_prefix(state_dir: Any) -> str:
    """The name prefix of the install's ask folders."""
    if not is_remote(state_dir):
        return tree.folder_prefix(state_dir)
    return state_dir.pipe.call("folder_prefix", state_dir)


def free_port(install: Any) -> str:
    """A free loopback port on the install's PC."""
    state = install.state_dir
    return state.pipe.call("free_port") if is_remote(state) else local_free_port()


def sidecar_link(install: Any) -> Any:
    """A link to the install's running sidecar (a remote one only dials rendezvous)."""
    state = install.state_dir
    return _RemoteLink(state) if is_remote(state) else link_of(install)


class _RemoteLink:
    def __init__(self, state_dir: RemotePath) -> None:
        self._state_dir = state_dir

    def rendezvous_dial(self, *args: Any, **kwargs: Any) -> dict:
        return self._state_dir.pipe.call("rendezvous_dial", self._state_dir, args, kwargs)


def run_cli(
    install: Any, program: str, words: Sequence[str], input: bytes = b"", timeout_s: float = 60
) -> subprocess.CompletedProcess:
    """Run the `rooms` or `sessions` CLI as the install; stdout and stderr come back as text."""
    state = install.state_dir
    if is_remote(state):
        done = state.pipe.call("cli", install.env(), program, list(words), input, timeout_s)
        return subprocess.CompletedProcess(words, done["code"], done["out"], done["err"])
    done = subprocess.run(
        cli_command(program, *words),
        env=install.env(),
        input=input,
        capture_output=True,
        timeout=timeout_s,
        check=False,
    )
    out, err = (data.decode("utf-8", "replace") for data in (done.stdout, done.stderr))
    return subprocess.CompletedProcess(words, done.returncode, out, err)


class RemoteClone(wip_repos.Clone):
    """A member's clone on the other PC."""

    def _on_clone(self, method: str, *args: Any) -> Any:
        return self.path.pipe.call("clone", self.path, method, args)

    def git(self, *args: str) -> str:
        """Run git in the clone."""
        return self._on_clone("git", *args)

    def write(self, name: str, text: str) -> None:
        """Write a work-tree file."""
        self._on_clone("write", name, text)

    def commit_all(self, message: str = "work") -> None:
        """Stage and commit everything."""
        self._on_clone("commit_all", message)

    def state(self, skip: str = "refs/signal/peers/") -> tuple:
        """`Clone.state`, taken on the other PC."""
        return tuple(json.loads(self._on_clone("state", skip)))


def clone_for(cluster: Any, member: str, root: Path, remote: Path, name: str) -> Any:
    """`make_clone` on the member's PC.

    With any install on another PC, every clone's origin becomes one shared address (two local
    folder paths would give two repo ids). Local-only runs are plain `make_clone`.
    """
    state = cluster[member].state_dir
    url = SHARED_REMOTE_URL.format(name=cluster.root.name)
    if is_remote(state):
        files = {
            p.relative_to(remote).as_posix(): p.read_bytes()
            for p in remote.rglob("*")
            if p.is_file()
        }
        cluster_dir = state.parent.parent
        path = state.pipe.call("make_clone", cluster_dir, files, name, url)
        return RemoteClone(path, remote)
    clone = wip_repos.make_clone(root, remote, name)
    if any(is_remote(i.state_dir) for i in cluster.installs.values()):
        clone.git("remote", "set-url", "origin", url)
    return clone
