"""Public API of claude_sessions.approvals: who may approve managed sessions' tool calls, and how.

Holds the permission-mode policy (bypassPermissions is refused), the Approver
interface, the describer for tool calls, the dialog and console approvers,
viewer presence, local full auto and the router that picks between them.
"""

from claude_sessions.approvals.approver import (
    ApprovalRequest,
    Approver,
    AutoAllower,
    CallRecorder,
    CallRefusedError,
)
from claude_sessions.approvals.chooser import OUTSIDE_ROOM_MESSAGE, ApprovalRouter
from claude_sessions.approvals.console_approver import ConsoleApprover
from claude_sessions.approvals.describe import describe_tool_call, is_shown_whole
from claude_sessions.approvals.dialog_approver import DialogApprover
from claude_sessions.approvals.full_auto_log import (
    BRIEF_COMMAND,
    MAX_DETAIL_CHARS,
    MAX_TITLE_CHARS,
    FullAutoLog,
    RoomCallLog,
    RunBrief,
    clean_brief_text,
    run_brief_command,
)
from claude_sessions.approvals.full_auto_state import FullAutoSwitch
from claude_sessions.approvals.modes import (
    ALLOWED_PERMISSION_MODES,
    BYPASS_PERMISSION_MODE,
    DEFAULT_PERMISSION_MODE,
    PermissionModeError,
    validate_permission_mode,
)
from claude_sessions.approvals.presence import ViewerPresence

__all__ = [
    "OUTSIDE_ROOM_MESSAGE",
    "ALLOWED_PERMISSION_MODES",
    "BRIEF_COMMAND",
    "BYPASS_PERMISSION_MODE",
    "DEFAULT_PERMISSION_MODE",
    "ApprovalRequest",
    "ApprovalRouter",
    "Approver",
    "AutoAllower",
    "CallRecorder",
    "CallRefusedError",
    "ConsoleApprover",
    "DialogApprover",
    "FullAutoLog",
    "FullAutoSwitch",
    "MAX_DETAIL_CHARS",
    "MAX_TITLE_CHARS",
    "PermissionModeError",
    "RoomCallLog",
    "RunBrief",
    "ViewerPresence",
    "clean_brief_text",
    "describe_tool_call",
    "is_shown_whole",
    "run_brief_command",
    "validate_permission_mode",
]
