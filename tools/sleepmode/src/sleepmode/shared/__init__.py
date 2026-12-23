"""Public API of sleepmode.shared: helpers more than one sleepmode package uses.

The one place that picks the Windows or the Linux way of starting and watching processes.
"""

import sys

if sys.platform == "win32":
    from sleepmode.shared.detached import popen_detached
    from sleepmode.shared.processes import end_process, is_process_alive, process_creation_time

    # Creation flag for a console program that must not flash a window.
    NO_WINDOW = 0x08000000
else:
    from sleepmode.shared.detached_linux import popen_detached
    from sleepmode.shared.processes_linux import (
        end_process,
        is_process_alive,
        process_creation_time,
    )

    NO_WINDOW = 0  # Linux has no console windows, and Popen rejects any creation flag

__all__ = [
    "NO_WINDOW",
    "end_process",
    "is_process_alive",
    "popen_detached",
    "process_creation_time",
]
