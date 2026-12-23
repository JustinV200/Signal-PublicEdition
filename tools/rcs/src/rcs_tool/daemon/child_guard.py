"""make_child_guard: the one place that picks how `gmcli sync` dies with the daemon.

Windows uses a kill-on-close job (child_job); elsewhere the kernel's parent-death
signal (parent_death).
"""

import os
import subprocess
from typing import Any, Protocol


class ChildGuard(Protocol):
    """Ties a child process's life to this process's."""

    def popen_kwargs(self) -> dict[str, Any]:
        """Extra Popen arguments the child must be started with."""
        ...

    def adopt(self, child: subprocess.Popen) -> bool:
        """Tie a started child to this process; False (logged) when it couldn't be."""
        ...


def make_child_guard() -> ChildGuard:
    """This platform's guard."""
    if os.name == "nt":
        from rcs_tool.daemon.child_job import ChildJob

        return ChildJob()
    from rcs_tool.daemon.parent_death import ParentDeathGuard

    return ParentDeathGuard()
