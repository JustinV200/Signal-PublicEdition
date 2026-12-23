"""No core dumps for the vault's own programs: a crash must not write secrets to disk."""

import sys


def disable_core_dumps() -> None:
    """Set this process's core size limit to 0 (POSIX; its children inherit it).

    systemd-coredump stores nothing for a process with that limit. Does nothing on Windows.

    Raises:
        OSError: The limit can't be set.
    """
    if sys.platform == "win32":
        return
    import resource

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
