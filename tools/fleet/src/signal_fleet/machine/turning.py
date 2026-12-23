"""Turning all of Signal off and on again on this PC, in the plan's order.

What move/'s turn_off, turn_on and what_is_on come down to. away.json is written before off and
deleted before on by the move order itself, so nothing restarts a daemon in between.
"""

import json
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from signal_fleet.errors import Refused
from signal_fleet.machine import on_demand
from signal_fleet.machine.jobs import wait_for_job_run
from signal_fleet.machine.proof import Proof, is_listening, sessions_ports
from signal_fleet.machine.switches import SESSIONS_TIMEOUT_S, Run, Switches, default_switches
from signal_fleet.move import WasOn
from signal_fleet.paths import FleetPaths, save_json
from signal_fleet.proc import run_program, tool_argv

OWN_TERMINAL = "open a terminal from the Start menu (or your desktop) and run it there"


class Machine:
    """This PC's Signal. One per command: it holds the proof's locks."""

    def __init__(
        self,
        paths: FleetPaths,
        *,
        job_limit_s: float,  # OLD_PC_LIMIT_S on the old PC, 0 on the new one
        switches: Switches | None = None,
        run: Run = run_program,
        ports: tuple[int, ...] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.switches = switches or default_switches(paths, run)
        self._paths = paths
        self._job_limit_s = job_limit_s
        self._run = run
        self._ports = ports
        self._sleep = sleep
        self._proof: Proof | None = None

    def refuse_own_terminal(self) -> None:
        """Step 1: never go on from a terminal that turning Signal off would end.

        Raises:
            Refused: this process descends from one that would be stopped.
        """
        if self.switches.ancestors_it_would_stop():
            raise Refused(OWN_TERMINAL)

    def what_is_on(self) -> WasOn:
        """Read only."""
        ports = sessions_ports(self._paths) if self._ports is None else self._ports[:1]
        return replace(self.switches.what_is_on(), sessions=any(map(is_listening, ports)))

    def turn_off(self) -> None:
        """Wait for a job run, turn everything off, prove it and keep the locks. Repeatable.

        Raises:
            StillRunning: names what's left.
        """
        self.refuse_own_terminal()
        wait_for_job_run(self._paths, self._job_limit_s, self._sleep, self._run)
        self._note_stopped()  # before the switches go off, which can end the voice hub too
        self._shut_sessions_down()
        self.switches.all_off()
        self._shut_sessions_down()  # one a task or unit started in between
        # After their clients are gone, so nothing starts them again.
        on_demand.stop(self._paths, self._run)
        self._proof = Proof(self._paths, self.switches, self._ports, self._sleep)
        self._proof.__enter__()

    def turn_on(
        self,
        was_on: WasOn,
        held: tuple[str, ...] = (),
        also: tuple[str, ...] = (),
        old_name: str = "the old PC",
    ) -> list[str]:
        """Release the locks and restore; returns words on what stayed off. Repeatable.

        Raises:
            FleetError: a switch that exists couldn't be turned on; run it again.
        """
        self.release_locks()
        words = self.switches.restore(was_on, held, also, old_name)
        words += on_demand.not_started_again(self._paths, self._stopped())
        self.forget_stopped()
        return words

    def forget_stopped(self) -> None:
        """A new move starts: what an earlier one stopped is no longer its business."""
        self._stopped_file.unlink(missing_ok=True)

    @property
    def _stopped_file(self) -> Path:
        return self._paths.state / "stopped.json"

    def _stopped(self) -> list[str]:
        """The daemons turn_off has stopped that nothing starts again by itself."""
        try:
            return list(json.loads(self._stopped_file.read_text(encoding="utf-8")))
        except (OSError, ValueError, TypeError):
            return []

    def _note_stopped(self) -> None:
        names = list(dict.fromkeys(self._stopped() + on_demand.up(self._paths)))
        if names:
            save_json(self._stopped_file, names)

    def release_locks(self) -> None:
        """Let the daemon locks go (also at the end of a handover)."""
        if self._proof:
            self._proof.close()

    def _shut_sessions_down(self) -> None:
        """`sessions shutdown`: never starts one, and the proof judges how it went."""
        if not (self._paths.repo_root / "tools" / "sessions" / ".venv").is_dir():
            return
        argv = tool_argv(self._paths.repo_root, "sessions", "shutdown")
        self._run(argv, cwd=self._paths.repo_root, timeout_s=SESSIONS_TIMEOUT_S)
