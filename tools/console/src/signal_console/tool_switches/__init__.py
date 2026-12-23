"""The tool switches' console side: the Show tab store, the defaults table and the rows.

Public API: `switch_rows`, `show_tab`, `set_show_tab`, `TOOL_SWITCHES_FILE`,
`has_active_switch`, `has_show_tab_switch`, `SHOW_TAB_DEFAULTS`, and the setup CLI calls
`read_setup`, `run_active`, `run_setup_write`, `parse_json_output` and `SetupFailed`.
Depends on `state_files` and `setup_cli`.
"""

from signal_console.tool_switches.defaults import (
    SHOW_TAB_DEFAULTS,
    has_active_switch,
    has_show_tab_switch,
)
from signal_console.tool_switches.setup_json import (
    SetupFailed,
    parse_json_output,
    read_setup,
    run_active,
    run_setup_write,
)
from signal_console.tool_switches.store import TOOL_SWITCHES_FILE, set_show_tab, show_tab
from signal_console.tool_switches.view import switch_rows

__all__ = [
    "SHOW_TAB_DEFAULTS",
    "SetupFailed",
    "TOOL_SWITCHES_FILE",
    "has_active_switch",
    "has_show_tab_switch",
    "parse_json_output",
    "read_setup",
    "run_active",
    "run_setup_write",
    "set_show_tab",
    "show_tab",
    "switch_rows",
]
