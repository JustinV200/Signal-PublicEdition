"""The desk group's tool pages: trading desk, KeyForge, job hunt, browser and vault.

Each tool is a subpackage whose `__init__` defines `PROVIDER` (see `tool_pages.discovery`);
`_shared` holds what they share and is skipped by discovery. The group's public API is the
actions the routes call.
"""

from signal_console.server.tool_pages.desk.jobhunt import (
    MAX_ATTACH_BYTES,
    AnswerConflict,
    AttachRefused,
    AttachTooLarge,
    RunNotStarted,
    RunRefused,
    SettingsRefused,
    add_note,
    answer_question,
    is_available,
    read_questions,
    read_settings,
    remove_note,
    safe_name,
    save_attachment,
    save_settings,
    skip_application,
    start_run,
    stop_run,
)
from signal_console.server.tool_pages.desk.keyforge import NotReady, open_window
from signal_console.server.tool_pages.desk.trading_desk import check_book, set_paused
from signal_console.server.tool_pages.desk.vault import (
    DialogOutcome,
    VaultNoAnswer,
    check_id_body,
    check_login_body,
    dialog_argv,
    run_vault_dialog,
)

__all__ = [
    "MAX_ATTACH_BYTES",
    "AnswerConflict",
    "AttachRefused",
    "AttachTooLarge",
    "DialogOutcome",
    "NotReady",
    "RunNotStarted",
    "RunRefused",
    "SettingsRefused",
    "VaultNoAnswer",
    "add_note",
    "answer_question",
    "check_book",
    "check_id_body",
    "check_login_body",
    "dialog_argv",
    "is_available",
    "open_window",
    "read_questions",
    "read_settings",
    "remove_note",
    "run_vault_dialog",
    "safe_name",
    "save_attachment",
    "save_settings",
    "set_paused",
    "skip_application",
    "start_run",
    "stop_run",
]
