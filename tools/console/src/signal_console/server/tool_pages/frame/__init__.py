"""The tool page frame's server half: the provider contract and what every page reads.

Public API: the contract (`Provider`, `ProviderContext`, `ToolReadError`), running a tool's
CLI (`tool_argv`, `run_tool_cli`, `last_line`, `TOOL_CLI_TIMEOUT_S`), the setup-backed parts
(`read_status`, `status_cache_for`, `shown_words`, `read_settings`, `save_settings`), the registry
(`load_registry`, `servers_to_tools`), the activity log (`ActivityLog`, `ToolActivity`,
`ActivityRecorder`, `BoundedMemory`, `ACTIVITY_DIR`, `clean_text`) and `read_part`.
Group packages import from here.
"""

from signal_console.server.tool_pages.frame.activity import (
    ACTIVITY_DIR,
    ActivityLog,
    ToolActivity,
    clean_text,
)
from signal_console.server.tool_pages.frame.contract import (
    Provider,
    ProviderContext,
    ToolReadError,
)
from signal_console.server.tool_pages.frame.parts import read_part
from signal_console.server.tool_pages.frame.recorder import ActivityRecorder, BoundedMemory
from signal_console.server.tool_pages.frame.registry import (
    ToolFacts,
    load_registry,
    servers_to_tools,
)
from signal_console.server.tool_pages.frame.settings import read_settings, save_settings
from signal_console.server.tool_pages.frame.status import (
    read_status,
    shown_words,
    status_cache_for,
)
from signal_console.server.tool_pages.frame.tool_cli import (
    TOOL_CLI_TIMEOUT_S,
    CliResult,
    last_line,
    run_tool_cli,
    tool_argv,
)
from signal_console.setup_snapshot import StatusCache

__all__ = [
    "ACTIVITY_DIR",
    "ActivityLog",
    "ActivityRecorder",
    "BoundedMemory",
    "CliResult",
    "Provider",
    "ProviderContext",
    "StatusCache",
    "TOOL_CLI_TIMEOUT_S",
    "ToolActivity",
    "ToolFacts",
    "ToolReadError",
    "clean_text",
    "last_line",
    "load_registry",
    "read_part",
    "read_settings",
    "read_status",
    "run_tool_cli",
    "save_settings",
    "servers_to_tools",
    "shown_words",
    "status_cache_for",
    "tool_argv",
]
