"""Words of the Allow/Deny dialogs for editing and removing a login (text is sanitised)."""

import sys

from signal_confirm import sanitize_text

from vault.dialogs.requests import VIA_AGENT, VIA_PAGE
from vault.store import POLICY_CONFIRM_KEY, POLICY_CONFIRM_NEVER, CredentialMeta

EDIT_TITLE = "Signal vault: change a login?"
REMOVE_TITLE = "Signal vault: remove a login?"
MAX_SHOWN_CHARS = 120
VIA_LINES = {
    VIA_PAGE: "Asked from the Vault page in the console.",
    VIA_AGENT: "Claude asked for this. Only allow it if you asked Claude to.",
    "": "Asked from a terminal.",
}
FILLS_ASK = "ask each time"
FILLS_NEVER = "without asking"
_ASKS_NEXT = "The vault asks for its passphrase if it hasn't since you logged in."
if sys.platform == "win32":
    FILLS_NEVER = "without asking (Windows Hello or the passphrase only)"
    _ASKS_NEXT = "Windows Hello (or the passphrase) asks next."
CLOSING_LINE = f"{_ASKS_NEXT} Deny is the default; this denies itself after 60 seconds."


def _shown(text: str) -> str:
    return sanitize_text(text, MAX_SHOWN_CHARS)


def _sites(origins: tuple[str, ...]) -> str:
    return ", ".join(_shown(origin) for origin in origins)


def _fills(meta: CredentialMeta) -> str:
    return FILLS_NEVER if meta.policy.get(POLICY_CONFIRM_KEY) == POLICY_CONFIRM_NEVER else FILLS_ASK


def via_line(via: str) -> str:
    """Return who asked, in words."""
    return VIA_LINES.get(via, VIA_LINES[""])


def edit_text(old: CredentialMeta, new: CredentialMeta, via: str, warning: str | None) -> str:
    """Spell out every changed field (old -> new) for the edit Allow dialog."""
    lines = [f"Change the login {_shown(old.name)} ({_shown(old.id)})?", "", via_line(via), ""]
    if new.name != old.name:
        lines.append(f"Name: {_shown(old.name)} → {_shown(new.name)}")
    if new.origins != old.origins:
        lines.append(f"Sites: {_sites(old.origins)} → {_sites(new.origins)}")
    if _fills(new) != _fills(old):
        lines.append(f"Fills: {_fills(old)} → {_fills(new)}")
    if warning:
        lines.append(f"WARNING: this looks like an excluded kind of account ({warning}).")
    return "\n".join([*lines, "", CLOSING_LINE])


def remove_text(meta: CredentialMeta, via: str) -> str:
    """Words for the remove Allow dialog."""
    lines = [
        f"Remove the login {_shown(meta.name)} ({_shown(meta.id)})?",
        f"Sites: {_sites(meta.origins)}",
        "",
        via_line(via),
        "",
        "The other logins are re-keyed. "
        "If the password may have leaked, change it on the site too.",
        CLOSING_LINE,
    ]
    return "\n".join(lines)
