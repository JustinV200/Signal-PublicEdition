"""DaemonContext: what a route handler or a worker can reach inside the running daemon.

Built once in main.py. Features share state through named components (a worker's `make` adds
one; a route fetches it) instead of editing shared files.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from signal_rooms.daemon.service import RoomsService, ServiceError
from signal_rooms.identity import LoadedIdentity
from signal_rooms.sidecar import SidecarLink


@dataclass
class DaemonContext:
    """The daemon's identity, state folder, service, sidecar link and feature components.

    Attributes:
        identity: The loaded install identity (the only place its key lives at runtime).
        state_dir: The state folder.
        service: The M3 operations (status, hello, peers, reload).
        link: The live sidecar link, or None while the sidecar isn't running.
        test_signing: True only when the test-signing gate is fully on (see signing_gate.py).
        components: Named objects workers publish for routes; use add_component/component.
    """

    identity: LoadedIdentity
    state_dir: Path
    service: RoomsService
    link: Callable[[], SidecarLink | None]
    test_signing: bool = False
    components: dict[str, Any] = field(default_factory=dict)

    def add_component(self, name: str, value: Any) -> None:
        """Publish `value` under `name`.

        Raises:
            RuntimeError: `name` is already taken.
        """
        if name in self.components:
            raise RuntimeError(f"component {name} is already added")
        self.components[name] = value

    def component(self, name: str) -> Any:
        """The component called `name`.

        Raises:
            ServiceError: It isn't there (its worker isn't running).
        """
        if name not in self.components:
            raise ServiceError(f"{name} isn't running")
        return self.components[name]
