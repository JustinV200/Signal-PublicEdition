"""Agent ops on installs: make, start, stop and call them, read their keys and room index.

The installs are the harness's own `Install`s, keyed by state folder, so nothing here can reach
an install the agent didn't make.
"""

import contextlib
import sys
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from types import SimpleNamespace

from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat
from installs import make_install, relay_config
from msg_echo import link_of
from proof_install import Install
from sessions_env import shutdown_sessions

from remote.calls import register
from remote.ops.files import Root
from signal_rooms import identity, store
from signal_rooms.code.ask import tree


class Installs:
    """Every install this agent has made."""

    def __init__(self, root: Root) -> None:
        self.root = root
        self.made: dict[Path, Install] = {}

    def ops(self) -> dict:
        """The install ops by name."""
        return {
            "create": self._create,
            "start": self._start,
            "stop": lambda state: self.made[state].stop(),
            "daemon": self._daemon,
            "identity": self._identity,
            "public_keys": lambda state: identity.public_keys(self.made[state].state_dir),
            "get_room": self._get_room,
            "register": self._register,
            "folder_prefix": lambda state: tree.folder_prefix(self.made[state].state_dir),
            "announce": self._announce,
            "rendezvous_dial": self._dial,
        }

    def stop_all(self) -> None:
        """Stop every rooms daemon, then its sessions daemon; one failure doesn't stop the rest.

        Rooms goes first, so it can't restart the sessions daemon in between.
        """
        for install in self.made.values():
            for stop in (install.stop, lambda i=install: shutdown_sessions(i)):
                try:
                    stop()
                except Exception as error:  # stderr reaches the host's terminal
                    with contextlib.suppress(OSError):  # the host may be gone
                        print(f"agent cleanup: {install.state_dir}: {error}", file=sys.stderr)

    def _create(
        self, cluster_dir: Path, name: str, relay_url: str | None, env: Mapping[str, str]
    ) -> dict:
        if not name.isalnum():
            raise ValueError(f"bad install name {name!r}")
        base = self.root.inside(cluster_dir)
        install = make_install(base, name, relay_config(relay_url), env)
        self.made[install.state_dir] = install
        return {
            "state_dir": install.state_dir,
            "rooms_home": install.rooms_home,
            "node_id": install.node_id,
        }

    def _start(self, state: Path, relay_only: bool, extra_env: Mapping[str, str]) -> None:
        self.made[state].extra_env = dict(extra_env)
        self.made[state].start(relay_only)

    def _daemon(self, state: Path, console: bool, path: str, body: dict, timeout_s: float) -> dict:
        install = self.made[state]
        return (install.console if console else install.client).call(path, body, timeout_s)

    def _identity(self, state: Path) -> dict:
        """A throwaway install's signing key: the host builds the fake room log with it."""
        loaded = identity.load_identity(self.made[state].state_dir)
        return {
            "seed": loaded.identity_key.private_bytes(
                Encoding.Raw, PrivateFormat.Raw, NoEncryption()
            ),
            "public": loaded.identity_public_key,
            "endpoint": loaded.endpoint_id,
        }

    def _get_room(self, state: Path, room: str) -> dict | None:
        entry = store.get_room(self.made[state].state_dir, room)
        return asdict(entry) if entry else None

    def _register(self, state: Path, home: Path, room: dict, records: list[dict]) -> None:
        register(
            self.made[state].state_dir, self.root.inside(home), SimpleNamespace(**room), records
        )

    def _announce(self, state: Path, room: str, repo_id: str) -> None:
        with contextlib.redirect_stdout(sys.stderr):
            from scenario_events import announce

        announce(self.made[state], room, repo_id)

    def _dial(self, state: Path, args: list, kwargs: dict) -> dict:
        # link_of reads the running sidecar's port and token from its own state file.
        return link_of(self.made[state]).rendezvous_dial(*args, **kwargs)
