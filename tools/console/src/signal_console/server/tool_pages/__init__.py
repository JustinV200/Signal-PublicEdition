"""Public API of signal_console.server.tool_pages: what each tool's page reads on the server.

`providers()` finds each tool's `Provider` (its `view` and `advanced` data); the frame
(`tool_pages.frame`) reads the rest (status, settings, activity) for any tool. The routes
are `server/routes/tool_pages`. Depends on `agents`, `setup_cli`, `tool_switches` and
`paths`; no tool package is imported.
"""

from signal_console.server.tool_pages.discovery import (
    ProviderRegistryError,
    discover_providers,
    providers,
)
from signal_console.server.tool_pages.frame import (
    ACTIVITY_DIR,
    ActivityLog,
    ActivityRecorder,
    Provider,
    ProviderContext,
    StatusCache,
    ToolActivity,
    ToolReadError,
    load_registry,
    read_part,
    read_settings,
    read_status,
    save_settings,
    servers_to_tools,
    shown_words,
    status_cache_for,
)

__all__ = [
    "ACTIVITY_DIR",
    "ActivityLog",
    "ActivityRecorder",
    "Provider",
    "ProviderContext",
    "ProviderRegistryError",
    "StatusCache",
    "ToolActivity",
    "ToolReadError",
    "discover_providers",
    "load_registry",
    "providers",
    "read_part",
    "read_settings",
    "read_status",
    "save_settings",
    "servers_to_tools",
    "shown_words",
    "status_cache_for",
]
