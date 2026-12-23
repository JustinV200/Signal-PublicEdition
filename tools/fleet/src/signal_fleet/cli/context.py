"""What a command runs against: this PC's paths, the network, programs and the owner.

The tests and the rehearsal build one with a stand-in network and fakes; `real_context` is the
only one the `fleet` command makes.
"""

import os
import sys
import time
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass, field

from signal_jsonstate import StateFileError, state_lock

from signal_fleet.errors import Refused
from signal_fleet.link import Net, TailscaleNet
from signal_fleet.machine import Machine
from signal_fleet.machine.switches import Run
from signal_fleet.paths import FleetPaths, real_paths
from signal_fleet.proc import run_program

# How the owner types a fleet command, in the Signal folder.
FLEET = "uv run --project tools/fleet fleet"
AGENT_VARIABLE = "SIGNAL_AGENT_ID"


def _is_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


@dataclass
class Context:
    """One command's surroundings."""

    paths: FleetPaths
    net: Net
    run: Run = run_program
    say: Callable[[str], None] = print
    ask: Callable[[str], str] = input
    is_terminal: Callable[[], bool] = _is_terminal
    env: Mapping[str, str] = field(default_factory=lambda: os.environ)
    sleep: Callable[[float], None] = time.sleep
    ports: tuple[int, ...] | None = None  # None: this install's sessions and console ports

    def machine(self, job_limit_s: float) -> Machine:
        """This PC's switches. `job_limit_s`: how long to wait for a job run."""
        return Machine(
            self.paths,
            job_limit_s=job_limit_s,
            run=self.run,
            ports=self.ports,
            sleep=self.sleep,
        )


def real_context() -> Context:
    """This PC, over Tailscale.

    Raises:
        Refused: not the main checkout.
    """
    return Context(paths=real_paths(), net=TailscaleNet())


def require_owner(ctx: Context) -> None:
    """For every command that changes something.

    Raises:
        Refused: run by an agent, or not in a terminal.
    """
    if ctx.env.get(AGENT_VARIABLE):
        raise Refused("run this in your own terminal; the move stops the agents")
    if not ctx.is_terminal():
        raise Refused("this asks you questions: run it in your own terminal window")


@contextmanager
def one_at_a_time(ctx: Context) -> Iterator[None]:
    """Hold this PC's fleet lock.

    Raises:
        Refused: another fleet command is running here.
    """
    lock = state_lock(ctx.paths.lock)
    try:
        lock.__enter__()
    except StateFileError:
        raise Refused(
            "another fleet command is already running on this PC; finish or stop it (Ctrl+C) first"
        ) from None
    try:
        yield
    finally:
        lock.__exit__(None, None, None)
