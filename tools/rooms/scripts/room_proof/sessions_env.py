"""Give installs their own sessions daemons, never the owner's real one.

Used by scenario_ask.py and scenario_agent.py. Each named install gets its own state folder,
port, temp folder and a stub agent, which spends no usage. `real_sessions` (ask with
`--real-agent`) runs the real Claude CLI instead. Every daemon started this way is shut down on
the way out.
"""

import subprocess
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path

from installs import ONLINE_WAIT_S, Cluster
from member_room import is_online
from proof_install import Install
from remote.calls import free_port, run_cli

from signal_rooms.paths import REPO_ROOT

CLOSED_PORT = "9"  # nothing listens there: no voice hub
SHUTDOWN_WAIT_S = 60
PORT_PREFIX = "PORT="  # as real_sessions_serve.py prints it
# Never shut down without these: a missing one would reach the owner's real sessions daemon.
ISOLATION = ("SESSIONS_STATE_DIR", "SESSIONS_DAEMON_PORT", "SIGNAL_SESSIONS_STUB_AGENT")


def _restart(cluster: Cluster, name: str, root: Path, env: Mapping[str, str]) -> None:
    """Restart the install on the sessions settings in `env`, its temp folders under `root`.

    Raises:
        RuntimeError: it didn't come back online.
    """
    install = cluster[name]
    temp = root / "temp"  # the install's temp folders go here, not into the owner's
    temp.mkdir(parents=True, exist_ok=True)
    install.stop()
    install.extra_env.update(env)
    # TMPDIR: Python's tempfile looks there first.
    install.extra_env.update(TMPDIR=str(temp), TEMP=str(temp), TMP=str(temp))
    install.start(cluster.options.relay_only)
    if install.wait_until(is_online, ONLINE_WAIT_S) is None:
        raise RuntimeError(f"install {name} didn't come back online")


def _isolate(cluster: Cluster, name: str, delay_s: int) -> None:
    """Restart the install with its own stub sessions settings."""
    # Short (sessions makes long paths below it) and on the install's own PC, beside its folders.
    root = cluster[name].state_dir.parent.parent / f"s-{name}"
    (root / "repos").mkdir(parents=True, exist_ok=True)
    env = {
        "SESSIONS_STATE_DIR": str(root / "state"),
        "SESSIONS_DAEMON_PORT": free_port(cluster[name]),
        "SESSIONS_REPO_ROOTS": str(root / "repos"),
        "SESSIONS_HUB_PORT": CLOSED_PORT,
        "SIGNAL_SESSIONS_STUB_AGENT": "1",
        "SIGNAL_SESSIONS_STUB_DELAY_S": str(delay_s),
    }
    _restart(cluster, name, root, env)


def shutdown_sessions(install: Install) -> None:
    """Shut the install's sessions daemon down, if it ever had one of its own."""
    if not all(install.extra_env.get(name) for name in ISOLATION):
        return
    done = run_cli(install, "sessions", ["shutdown"], timeout_s=SHUTDOWN_WAIT_S)
    if done.returncode != 0:
        print(f"a sessions daemon didn't shut down; stop it by hand: {install.state_dir}")


@contextmanager
def isolated_sessions(cluster: Cluster, names: str, delay_s: int = 0) -> Iterator[None]:
    """Each named install restarted on its own stub sessions daemon until the block ends."""
    try:
        for name in names:
            _isolate(cluster, name, delay_s)
        yield
    finally:
        for name in names:
            shutdown_sessions(cluster[name])


@contextmanager
def real_sessions(cluster: Cluster, name: str) -> Iterator[None]:
    """The install restarted on its own sessions daemon with the real Claude CLI.

    Raises:
        RuntimeError: that daemon didn't start, or the install didn't come back online.
    """
    if name in cluster.options.remotes:  # it needs a logged-in Claude CLI there
        raise RuntimeError("--real-agent can't run an install on another PC")
    root = cluster.root / f"s-{name}"
    root.mkdir(parents=True, exist_ok=True)
    project = str(REPO_ROOT / "tools" / "sessions")
    command = ["uv", "run", "--project", project, "--frozen", "--no-sync", "python"]
    command += [str(Path(__file__).with_name("real_sessions_serve.py")), str(root)]
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as run:
        try:
            port = next((line for line in run.stdout if line.startswith(PORT_PREFIX)), None)
            if port is None:
                raise RuntimeError("the proof's sessions daemon didn't start")
            env = {
                "SESSIONS_STATE_DIR": str(root / "state"),
                "SESSIONS_DAEMON_PORT": port.removeprefix(PORT_PREFIX).strip(),
                "SESSIONS_REPO_ROOTS": str(root),
                "SESSIONS_HUB_PORT": CLOSED_PORT,
            }
            _restart(cluster, name, root, env)
            yield
        finally:
            run.stdin.close()  # its word to shut the daemon down
            try:
                run.wait(SHUTDOWN_WAIT_S)
            except subprocess.TimeoutExpired:
                print(f"the proof's sessions daemon didn't shut down; killed pid {run.pid}")
                run.kill()
