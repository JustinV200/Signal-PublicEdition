"""RemoteInstall: a proof Install whose state, daemon and sidecar live on the other PC.

It is an Install (status and wait_until are inherited); creating, starting, stopping and daemon
calls are forwarded to the agent.
"""

from collections.abc import Mapping
from typing import Any

from proof_install import Install

from remote.path import RemotePath
from signal_rooms.daemon.client import QUICK_TIMEOUT_S, DaemonClient
from signal_rooms.paths import ROOMS_HOME_ENV, STATE_DIR_ENV


class RemoteClient(DaemonClient):
    """A DaemonClient whose requests the agent sends to its own daemon."""

    def __init__(self, state_dir: RemotePath, *, console: bool = False) -> None:
        super().__init__(state_dir, console=console)

    def call(
        self, path: str, body: dict[str, Any], timeout_s: float = QUICK_TIMEOUT_S
    ) -> dict[str, Any]:
        """One daemon request on the other PC (raises DaemonError as the local client does)."""
        return self._state_dir.pipe.call(
            "daemon", self._state_dir, self._console, path, body, timeout_s
        )


class RemoteInstall(Install):
    """An install on the other PC; `state_dir` and `rooms_home` are RemotePaths."""

    def __init__(
        self,
        state_dir: RemotePath,
        node_id: str,
        rooms_home: RemotePath,
        extra_env: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(state_dir, node_id, rooms_home, extra_env)
        self.client = RemoteClient(state_dir)
        self.console = RemoteClient(state_dir, console=True)

    @classmethod
    def create(
        cls,
        cluster_dir: RemotePath,
        name: str,
        relay_url: str | None,
        extra_env: Mapping[str, str],
    ) -> "RemoteInstall":
        """Have the agent make install `name` under `cluster_dir`."""
        made = cluster_dir.pipe.call("create", cluster_dir, name, relay_url, dict(extra_env))
        return cls(made["state_dir"], made["node_id"], made["rooms_home"], extra_env)

    def env(self) -> dict[str, str]:
        """The settings the daemon gets on top of the other PC's own environment."""
        folders = {STATE_DIR_ENV: str(self.state_dir), ROOMS_HOME_ENV: str(self.rooms_home)}
        return {**folders, **self.extra_env}

    def start(self, relay_only: bool = False) -> None:
        """Have the agent run this install's daemon with its current `extra_env`."""
        self.state_dir.pipe.call("start", self.state_dir, relay_only, self.extra_env)

    def stop(self) -> bool:
        """Have the agent stop the daemon; False when something kept running."""
        return self.state_dir.pipe.call("stop", self.state_dir)
