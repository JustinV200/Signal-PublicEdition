"""vault.dialogs: the owner's own login window, and the reply protocol of `vault dialog`.

Importing this package never loads tkinter; only `login_window` does, and only when asked.
"""

from vault.dialogs.child import run_dialog_child
from vault.dialogs.reply import REASON_ERROR, DialogReply, parse_reply, reply_line
from vault.dialogs.requests import LoginDialogRequest, LoginDialogResult

__all__ = [
    "REASON_ERROR",
    "DialogReply",
    "LoginDialogRequest",
    "LoginDialogResult",
    "parse_reply",
    "reply_line",
    "run_dialog_child",
]
