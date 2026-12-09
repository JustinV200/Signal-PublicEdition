"""Public API of trading_desk.daemon: the asyncio daemon that runs every book unattended.

`main()` is what `trading-desk run` calls; `run_daemon(settings, stop_event=..., state=...)`
runs it inside an existing event loop. `DaemonState` / `BookStatus` are the in-process
status the local HTTP API reads (pause with `state.set_paused`).
"""

from trading_desk.daemon.cycles import BookStatus, DaemonState
from trading_desk.daemon.lock import DaemonRunningError
from trading_desk.daemon.run import main, run_daemon

__all__ = ["BookStatus", "DaemonRunningError", "DaemonState", "main", "run_daemon"]
