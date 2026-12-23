"""The job hunt page's provider (`PROVIDER`) and its two actions, `start_run` and `stop_run`.

Public API: `PROVIDER` (found by tool page discovery), `start_run`, `stop_run`, `RunRefused`
(the route answers 409) and `RunNotStarted` (504); the needs-info questions calls through the
`jobhunt` CLI (`questions_cli.py`: `read_questions`, `answer_question`, `skip_application`,
`AnswerConflict`); the settings and notes calls through the
`jobhunt` CLI (`settings_cli.py`: `read_settings`, `save_settings`, `add_note`, `remove_note`,
`is_available`, `SettingsRefused`); and the attachment saver (`attachments.py`: `safe_name`,
`save_attachment`, `AttachRefused`, `AttachTooLarge`).
"""

from signal_console.server.tool_pages.desk.jobhunt.actions import (
    RunNotStarted,
    RunRefused,
    start_run,
    stop_run,
)
from signal_console.server.tool_pages.desk.jobhunt.attachments import (
    MAX_ATTACH_BYTES,
    AttachRefused,
    AttachTooLarge,
    safe_name,
    save_attachment,
)
from signal_console.server.tool_pages.desk.jobhunt.provider import PROVIDER
from signal_console.server.tool_pages.desk.jobhunt.questions_cli import (
    AnswerConflict,
    answer_question,
    read_questions,
    skip_application,
)
from signal_console.server.tool_pages.desk.jobhunt.settings_cli import (
    SettingsRefused,
    add_note,
    is_available,
    read_settings,
    remove_note,
    save_settings,
)

__all__ = [
    "MAX_ATTACH_BYTES",
    "PROVIDER",
    "AttachRefused",
    "AttachTooLarge",
    "AnswerConflict",
    "RunNotStarted",
    "RunRefused",
    "SettingsRefused",
    "add_note",
    "answer_question",
    "is_available",
    "read_questions",
    "read_settings",
    "remove_note",
    "safe_name",
    "save_attachment",
    "save_settings",
    "skip_application",
    "start_run",
    "stop_run",
]
