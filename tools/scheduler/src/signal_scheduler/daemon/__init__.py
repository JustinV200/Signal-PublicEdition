"""The scheduler daemon: fires due time slots and queued runs through the guards.

Public API: run_daemon(state_dir, stop), is_daemon_running(state_dir), Daemon (tick(now)),
DaemonDeps, RunState (the run memory; `scheduler list` reads its counts).
Depends on: store, history, triggers, validate, guards, actions, client.
"""

from signal_scheduler.daemon.engine import Daemon
from signal_scheduler.daemon.execute import DaemonDeps
from signal_scheduler.daemon.main import is_daemon_running, run_daemon
from signal_scheduler.daemon.run_state import RunState

__all__ = ["Daemon", "DaemonDeps", "RunState", "is_daemon_running", "run_daemon"]
