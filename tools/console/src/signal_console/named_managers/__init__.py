"""Public API of signal_console.named_managers: Settings > Named managers' file (README.md)."""

from signal_console.named_managers.fields import MAX_NAME_CHARS
from signal_console.named_managers.reader import read_managers
from signal_console.named_managers.writer import (
    ManagerError,
    ManagerRefused,
    delete_manager,
    has_last_good,
    restore_last_good,
    save_manager,
)

__all__ = [
    "MAX_NAME_CHARS",
    "ManagerError",
    "ManagerRefused",
    "delete_manager",
    "has_last_good",
    "read_managers",
    "restore_last_good",
    "save_manager",
]
