"""Public API of signal_console.setup_snapshot: the console's one cache of setup's status.

`status_cache_for(runner)` is the cache every console read of setup status, the tool list
and the task list goes through; `StatusSnapshot` is what it holds; `run_refresher` keeps it
warm; `SNAPSHOT_FILE` names its saved copy in .state.
"""

from signal_console.setup_snapshot.cache import StatusCache
from signal_console.setup_snapshot.model import StatusSnapshot
from signal_console.setup_snapshot.persist import SNAPSHOT_FILE
from signal_console.setup_snapshot.reads import BACKGROUND_JOBS, FORCED_JOBS
from signal_console.setup_snapshot.refresher import run_refresher
from signal_console.setup_snapshot.registry import status_cache_for

__all__ = [
    "BACKGROUND_JOBS",
    "FORCED_JOBS",
    "SNAPSHOT_FILE",
    "StatusCache",
    "StatusSnapshot",
    "run_refresher",
    "status_cache_for",
]
