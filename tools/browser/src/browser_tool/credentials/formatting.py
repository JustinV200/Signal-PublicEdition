"""Turn credential results into the short texts the model sees.

fill_login's result is only "ok" or "failed: <reason>". The reason must look like
a short code (lowercase letters, digits, underscores); anything else becomes
"error", so even a buggy vault can't echo a value through the reason.
"""

import os
import re
import sys
from collections.abc import Mapping

from browser_tool.credentials.types import AddResult, CredentialInfo, FillResult

FILL_OK = "ok"
FALLBACK_REASON = "error"
NO_CREDENTIALS = "no credentials in the vault"
_SAFE_REASON = re.compile(r"[a-z][a-z0-9_]{0,39}")
_MAX_FIELD_CHARS = 120
# The vault reasons a missing desktop can cause: its window couldn't be shown.
_NO_WINDOW_REASONS = frozenset({"denied", "locked", "error"})
NO_DESKTOP_HINT = (
    " (no desktop session here, so the vault can't show its window; the owner has to be at the PC)"
)
LOCKED_HINT = (
    " (the owner has to type the vault passphrase at the PC; don't retry until they say so)"
)


def format_fill_result(result: FillResult) -> str:
    """Return "ok" or "failed: <reason code>"."""
    if result.ok:
        return FILL_OK
    return f"failed: {safe_reason(result.reason)}"


def format_add_result(result: AddResult) -> str:
    """Return "added <id>: ..." or "not added: <reason code>". Never echoes vault text."""
    if result.ok:
        return (
            f"added {_one_line(result.credential_id)}: the owner typed the username and "
            "password in the vault's window; you never see them"
        )
    return f"not added: {safe_reason(result.reason)}"


def linux_hint(
    reason: str, platform: str = sys.platform, environ: Mapping[str, str] = os.environ
) -> str:
    """What to add to a failed result on Linux: why, and what the owner has to do.

    Args:
        reason: The vault's reason code.
        platform: sys.platform; "" is returned on Windows.
        environ: Where DISPLAY is looked for.
    """
    if platform == "win32":
        return ""
    if not environ.get("DISPLAY") and reason in _NO_WINDOW_REASONS:
        return NO_DESKTOP_HINT
    return LOCKED_HINT if reason == "locked" else ""


def safe_reason(reason: str) -> str:
    """Return `reason` if it is a short code, else "error"."""
    return reason if _SAFE_REASON.fullmatch(reason) else FALLBACK_REASON


def format_credentials(credentials: list[CredentialInfo]) -> str:
    """One line per credential: id, label, origins, username hint."""
    if not credentials:
        return NO_CREDENTIALS
    lines = []
    for credential in credentials:
        origins = ", ".join(_one_line(origin) for origin in credential.origins)
        lines.append(
            f"- {_one_line(credential.id)}: {_one_line(credential.label)}"
            f" | origins: {origins}"
            f" | user: {_one_line(credential.username_hint)}"
        )
    return "\n".join(lines)


def _one_line(text: str) -> str:
    flat = " ".join(text.split())
    return flat[:_MAX_FIELD_CHARS]
