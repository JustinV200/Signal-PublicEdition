"""Public API of rcs_tool.daemon: the sync supervisor, the new-text watcher and health alerts."""

from rcs_tool.daemon.alerts import brief_key, new_text_entry
from rcs_tool.daemon.health import ALERTS, HealthAlerts, HealthSignals
from rcs_tool.daemon.loop import DaemonAlreadyRunningError, DaemonLoop, run_daemon
from rcs_tool.daemon.supervisor import SyncSupervisor
from rcs_tool.daemon.watcher import Watcher
from rcs_tool.daemon.watermark import load_watermark, reset_watermark

__all__ = [
    "ALERTS",
    "DaemonAlreadyRunningError",
    "DaemonLoop",
    "HealthAlerts",
    "HealthSignals",
    "SyncSupervisor",
    "Watcher",
    "brief_key",
    "load_watermark",
    "new_text_entry",
    "reset_watermark",
    "run_daemon",
]
