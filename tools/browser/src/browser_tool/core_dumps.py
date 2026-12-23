"""No core dumps for a process that runs vault fills (the MCP server and visit mode).

The vault runs inside that process, so a crash must not write a login to disk
(the same as the vault's own core_dumps.py).
"""

import sys


def disable_core_dumps() -> None:
    """Set this process's core size limit to 0 on Linux; Windows needs nothing.

    Raises:
        OSError: The limit can't be set.
    """
    if sys.platform == "win32":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
