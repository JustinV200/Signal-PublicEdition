"""The schedule group's tool pages: the Scheduler page (see README.md).

Discovery imports every non-underscore module here and wants a `PROVIDER` in each, so only
`scheduler.py` is public; the helpers are underscore modules. The group's public API is what
the scheduler routes call: `PROVIDER`, the scheduler runner (`SchedulerCall`, `run_scheduler`,
`scheduler_write`), the id checks, `contract_tools`, `fetch_waits`, `tool_action`,
`tool_set`, `setup_autostart`, `SETUP_ACTIONS`, `check_when_text`, `check_option_name`,
`check_options`, `item_label`, `local_wait`, `page_item`, `read_mail_accounts`
(from comms), `read_repos`, `DIALOG_CALL_TIMEOUT_S` and `to_local_iso`.
"""

from signal_console.server.tool_pages.comms import read_mail_accounts
from signal_console.server.tool_pages.schedule._cli import (
    DIALOG_CALL_TIMEOUT_S,
    SchedulerCall,
    run_scheduler,
)
from signal_console.server.tool_pages.schedule._ids import (
    MAX_COMMANDS_JSON_CHARS,
    MAX_ITEM_JSON_CHARS,
    MAX_SUMMARY_CHARS,
    MAX_TRIGGER_JSON_CHARS,
    TOOL_ACTIONS,
    check_contract_id,
    check_history_id,
    check_history_limit,
    check_item_id,
    check_json_size,
    check_option_name,
    check_options,
    check_wait_id,
    check_when_text,
)
from signal_console.server.tool_pages.schedule._setup_writes import SETUP_ACTIONS, setup_autostart
from signal_console.server.tool_pages.schedule._sources import (
    contract_tools,
    fetch_waits,
    local_wait,
    read_repos,
    to_local_iso,
)
from signal_console.server.tool_pages.schedule._writes import (
    item_label,
    page_item,
    scheduler_write,
    tool_action,
    tool_set,
)
from signal_console.server.tool_pages.schedule.scheduler import PROVIDER

__all__ = [
    "DIALOG_CALL_TIMEOUT_S",
    "MAX_COMMANDS_JSON_CHARS",
    "MAX_ITEM_JSON_CHARS",
    "MAX_SUMMARY_CHARS",
    "MAX_TRIGGER_JSON_CHARS",
    "PROVIDER",
    "SETUP_ACTIONS",
    "TOOL_ACTIONS",
    "SchedulerCall",
    "check_contract_id",
    "check_history_id",
    "check_history_limit",
    "check_item_id",
    "check_json_size",
    "check_option_name",
    "check_options",
    "check_wait_id",
    "check_when_text",
    "contract_tools",
    "fetch_waits",
    "item_label",
    "local_wait",
    "page_item",
    "read_mail_accounts",
    "read_repos",
    "run_scheduler",
    "scheduler_write",
    "setup_autostart",
    "to_local_iso",
    "tool_action",
    "tool_set",
]
