"""Cluster: N throwaway rooms installs under one temp root, for the live proof scenarios.

Each install gets `<root>/<name>/state` and `<root>/<name>/home`, its own keys and its own real
daemon and sidecar. A scenario receives a started Cluster; the runner starts and stops it.
"""

import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from proof_install import POLL_S, Install, remove_tree  # noqa: E402
from remote.install import RemoteInstall  # noqa: E402
from two_installs import CLEANUP_WAIT_S, ONLINE_WAIT_S  # noqa: E402

from signal_rooms.daemon.api.signing_gate import (  # noqa: E402
    TEST_SIGNING_ENV,
    TEST_SIGNING_MARKER,
)
from signal_rooms.relays import RelayConfig, validate_relays  # noqa: E402

Check = tuple[bool, str]


@dataclass(frozen=True)
class ProofOptions:
    """What the runner's flags mean: diagnostic relay-only, a custom relay, keep the folders."""

    relay_only: bool = False
    relay_url: str | None = None
    keep: bool = False
    extra_env: Mapping[str, str] = field(default_factory=dict)
    real_agent: bool = False  # scenario_ask: the real Claude CLI, which spends plan usage
    remotes: Mapping[str, Any] = field(default_factory=dict)  # install name to its agent's Pipe


def wait_for[T](
    probe: Callable[[], T | None], timeout_s: float, poll_s: float = POLL_S
) -> T | None:
    """Call `probe` until it returns something other than None or time runs out (then None)."""
    deadline = time.monotonic() + timeout_s
    result = probe()
    while result is None and time.monotonic() < deadline:
        time.sleep(poll_s)
        result = probe()
    return result


def relay_config(relay_url: str | None) -> RelayConfig:
    """The relay list for a proof install: public, or only `relay_url`.

    Raises:
        RelayConfigError: the url is not a usable https relay url.
    """
    return validate_relays("custom", [relay_url]) if relay_url else RelayConfig()


def make_install(
    root: Path, name: str, relays: RelayConfig, extra_env: Mapping[str, str]
) -> Install:
    """Install `name` under `root` (display name "Proof <NAME>"), test signing marked on."""
    state = root / name / "state"
    state.mkdir(parents=True, exist_ok=True)
    (state / TEST_SIGNING_MARKER).write_text("proof install", encoding="utf-8")
    return Install.create(
        state,
        f"Proof {name.upper()}",
        rooms_home=root / name / "home",
        relays=relays,
        extra_env=extra_env,
    )


def _is_online(status: dict) -> bool:
    """True once the install's sidecar runs and has reached a home relay."""
    return bool(status["sidecar"]["running"] and status["sidecar"]["home_relay"])


class Cluster:
    """Named installs sharing one temp root. Use `Cluster.create`, and `with` to clean up."""

    def __init__(self, root: Path, names: Sequence[str], options: ProofOptions) -> None:
        """Remember the settings only; `create` makes the installs."""
        self.root = root
        self.names = tuple(names)
        self.options = options
        self.installs: dict[str, Install] = {}

    @classmethod
    def create(cls, root: Path, names: Sequence[str], options: ProofOptions) -> "Cluster":
        """Make one install per name, on the other PC for the names in `options.remotes`.

        Raises:
            RelayConfigError: `options.relay_url` is not a usable https relay url (nothing is made).
        """
        relays = relay_config(options.relay_url)
        cluster = cls(root, names, options)
        # Proof installs sign with test signing on, so a scenario can post through the console.
        env = {**options.extra_env, TEST_SIGNING_ENV: "1"}
        cluster_dirs = {}  # one folder per agent, as `root` is here
        for name in names:
            pipe = options.remotes.get(name)
            if pipe is None:
                cluster.installs[name] = make_install(root, name, relays, env)
                continue
            if pipe not in cluster_dirs:
                cluster_dirs[pipe] = pipe.call("new_cluster", root.name)
            cluster.installs[name] = RemoteInstall.create(
                cluster_dirs[pipe], name, options.relay_url, env
            )
        return cluster

    def __getitem__(self, name: str) -> Install:
        return self.installs[name]

    def start_all(self, wait_s: float = ONLINE_WAIT_S) -> list[Check]:
        """Start every daemon, then wait for each to be online; one check per install."""
        for install in self.installs.values():
            install.start(self.options.relay_only)
        checks: list[Check] = []
        for name, install in self.installs.items():
            online = install.wait_until(_is_online, wait_s) is not None
            checks.append((online, f"install {name} online at a relay"))
        return checks

    def stop_all(self) -> list[Check]:
        """Stop every install even when one fails; one check per install."""
        checks: list[Check] = []
        for name, install in self.installs.items():
            try:
                clean = install.stop()
            except Exception as error:  # keep stopping the rest
                print(f"stopping install {name} failed: {error}")
                clean = False
            checks.append((clean, f"install {name} stopped cleanly"))
        return checks

    def close(self) -> list[Check]:
        """Stop everything, then delete the root unless `keep`. Returns the stop checks."""
        checks = self.stop_all()
        # The agents delete their own folders when they end; this only tells them not to.
        if self.options.keep:
            for pipe in set(self.options.remotes.values()):
                try:
                    pipe.call("keep")
                except Exception as error:  # a dead pipe mustn't lose the results
                    checks.append((False, f"the other PC wasn't told to keep: {error}"))
            print(f"kept {self.root}")
        elif not remove_tree(self.root, CLEANUP_WAIT_S):
            print(f"could not delete {self.root}; remove it by hand")
        return checks

    def __enter__(self) -> "Cluster":
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()
