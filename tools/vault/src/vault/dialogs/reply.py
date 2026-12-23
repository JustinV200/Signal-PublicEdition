"""The one-line JSON reply `vault dialog` prints, and the parser callers use to read it.

The reply never holds a secret: only a reason code, the credential id and its display name.
"""

import json
from dataclasses import dataclass

from vault.store import CREDENTIAL_ID_PATTERN, MAX_NAME_CHARS

REASON_ADDED = "added"
REASON_PASSWORD_CHANGED = "password_changed"
REASON_EDITED = "edited"
REASON_REMOVED = "removed"
REASON_CANCELLED = "cancelled"
REASON_TIMED_OUT = "timed_out"
REASON_DENIED = "denied"
REASON_LOCKED = "locked"
REASON_EXISTS = "exists"
REASON_NOT_FOUND = "not_found"
REASON_UNCHANGED = "unchanged"
REASON_BUSY = "busy"
REASON_NO_VAULT = "no_vault"
REASON_MALFORMED = "malformed"
REASON_TAMPERED = "tampered"
REASON_INVALID = "invalid"
REASON_ERROR = "error"

OK_REASONS = frozenset({REASON_ADDED, REASON_PASSWORD_CHANGED, REASON_EDITED, REASON_REMOVED})
FAIL_REASONS = frozenset(
    {
        REASON_CANCELLED,
        REASON_TIMED_OUT,
        REASON_DENIED,
        REASON_LOCKED,
        REASON_EXISTS,
        REASON_NOT_FOUND,
        REASON_UNCHANGED,
        REASON_BUSY,
        REASON_NO_VAULT,
        REASON_MALFORMED,
        REASON_TAMPERED,
        REASON_INVALID,
        REASON_ERROR,
    }
)


@dataclass(frozen=True)
class DialogReply:
    """The outcome of one `vault dialog` command."""

    reason: str
    credential_id: str = ""
    name: str = ""

    @property
    def ok(self) -> bool:
        """True only for the four success reasons."""
        return self.reason in OK_REASONS


def _is_id(value: object) -> bool:
    """True for a valid credential id or the empty string."""
    return isinstance(value, str) and (
        value == "" or CREDENTIAL_ID_PATTERN.fullmatch(value) is not None
    )


def reply_line(reply: DialogReply) -> str:
    """Return the reply as one JSON line (sorted keys); the id is "" unless it is a valid id."""
    credential_id = reply.credential_id if _is_id(reply.credential_id) else ""
    return json.dumps(
        {"id": credential_id, "name": reply.name, "ok": reply.ok, "reason": reply.reason},
        sort_keys=True,
        ensure_ascii=True,
    )


def parse_reply(stdout: str) -> DialogReply:
    """Read the last non-empty line as a reply; anything unexpected is `error`. Never raises."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    try:
        fields = json.loads(lines[-1])
        reason, ok = fields["reason"], fields["ok"]
        credential_id, name = fields["id"], fields["name"]
    except (IndexError, ValueError, KeyError, TypeError):
        return DialogReply(REASON_ERROR)
    known = reason in OK_REASONS or reason in FAIL_REASONS
    if not (known and ok is (reason in OK_REASONS) and _is_id(credential_id)):
        return DialogReply(REASON_ERROR)
    if not isinstance(name, str) or len(name) > MAX_NAME_CHARS:
        return DialogReply(REASON_ERROR)
    return DialogReply(reason, credential_id, name)
