"""Public API of signal_console.ui_prefs: the header usage windows (plan D2)."""

from signal_console.ui_prefs.store import (
    UI_FILE,
    USAGE_WINDOWS,
    UiPrefsError,
    load_ui_prefs,
    save_ui_prefs,
)

__all__ = [
    "UI_FILE",
    "USAGE_WINDOWS",
    "UiPrefsError",
    "load_ui_prefs",
    "save_ui_prefs",
]
