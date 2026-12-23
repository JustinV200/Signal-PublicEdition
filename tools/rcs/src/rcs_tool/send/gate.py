"""SendGate: the optional Allow/Deny dialog before a text to someone else (rcs.toml send.confirm).

The same pattern as mail's SendGate (tools/mail/src/mail_tool/service/send_gate.py),
copied rather than imported: the shared signal_confirm dialog names the
recipient (masked, as the send log does) and shows the start of the text, each
line flattened by sanitize_text so a text can't fake extra lines. Deny is the
default, Allow needs a mouse click, and no answer within the timeout is Deny.
"""

from collections.abc import Callable

from signal_confirm import confirm, sanitize_text

DIALOG_TITLE = "Signal texts: send this text?"
CONFIRM_TIMEOUT_S = 120
PREVIEW_LINES = 6
MAX_LINE_CHARS = 120

# (title, message, *, timeout_s) -> True only for Allow. The real one is signal_confirm.confirm.
AskOwner = Callable[..., bool]


def confirm_text(label: str, text: str) -> str:
    """The dialog body for texting `text` to `label` (the masked recipient)."""
    lines = [line for line in text.splitlines() if line.strip()]
    preview = [sanitize_text(line, MAX_LINE_CHARS) for line in lines[:PREVIEW_LINES]]
    if len(lines) > PREVIEW_LINES:
        preview.append(f"... ({len(lines) - PREVIEW_LINES} more lines)")
    return "\n".join(
        [
            "Claude wants to send this text.",
            "",
            f"To: {sanitize_text(label, MAX_LINE_CHARS)}",
            "",
            *preview,
            "",
            "Only click Allow if you want exactly this sent.",
            f"Deny is the default. This denies itself after {CONFIRM_TIMEOUT_S} seconds.",
        ]
    )


class SendGate:
    """Asks the owner before each send when send.confirm is on; otherwise always allows."""

    def __init__(self, is_enabled: bool, ask: AskOwner = confirm) -> None:
        """Args: is_enabled: rcs.toml send.confirm; ask: the dialog (signal_confirm.confirm)."""
        self._is_enabled = is_enabled
        self._ask = ask

    def allows(self, label: str, text: str) -> bool:
        """True when the send may go ahead. Blocks while the dialog is open."""
        if not self._is_enabled:
            return True
        return self._ask(DIALOG_TITLE, confirm_text(label, text), timeout_s=CONFIRM_TIMEOUT_S)
