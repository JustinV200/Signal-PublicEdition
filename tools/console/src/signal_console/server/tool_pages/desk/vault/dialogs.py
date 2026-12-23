"""Runs `vault dialog ...` for the Vault page and turns its one reply line into words.

The vault shows its own window (or Allow dialog) and seals the secret itself: no username or
password passes through here, and the CLI's raw output is never passed on. Only the allowlisted
reply fields are read (reason, ok, id, name); anything else reads as "the vault didn't answer".
"""

import json
from dataclasses import dataclass

from signal_console.server.tool_pages.desk.vault.requests import LoginFields
from signal_console.server.tool_pages.desk.vault.store import ID_PATTERN, MAX_NAME_CHARS
from signal_console.server.tool_pages.frame import (
    ToolReadError,
    clean_text,
    last_line,
    run_tool_cli,
    tool_argv,
)

# Longer than the vault's own worst case (its child limit is 460 s: the 180 s window plus the
# Linux passphrase retries), so this only kills a hung prompt.
VAULT_DIALOG_TIMEOUT_S = 480.0
VIA = "--via=page"
OK_REASONS = ("added", "password_changed", "edited", "removed")
# reason -> words; `{label}` is the login's name (else its id), `{id}` its id.
WORDS = {
    "added": "Added {label}",
    "password_changed": "Changed the password for {label}",
    "edited": "Saved {label}",
    "removed": "Removed {label}",
    "cancelled": "Nothing saved: the vault window was cancelled",
    "timed_out": "Nothing saved: the vault window closed itself after 3 minutes",
    "denied": "Nothing changed: you denied it in the vault's dialog",
    "locked": (
        "Nothing saved: the vault didn't unlock (Windows Hello or the passphrase was cancelled)"
    ),
    "exists": "{id} is already in the vault: pick another id",
    "not_found": "{id} isn't in the vault any more",
    "unchanged": "Nothing to save: no field changed",
    "busy": "A vault window is already open on this PC: finish or cancel it first",
    "no_vault": "No vault yet: create it in your own terminal first",
    "malformed": "store.json is malformed: nothing was changed",
    "tampered": "A login didn't verify: nothing was changed",
    "invalid": "The vault refused these fields",
    "error": "The vault hit an error: nothing was changed",
}


class VaultNoAnswer(ToolReadError):
    """The CLI didn't answer with a reply line (the route answers 502)."""


@dataclass(frozen=True)
class DialogOutcome:
    """What the vault said: safe to send to the page as is."""

    ok: bool
    reason: str
    words: str
    credential_id: str
    name: str


def dialog_argv(kind: str, credential_id: str, fields: LoginFields | None = None) -> list[str]:
    """The argv of `vault dialog <kind> <id> ...`; every option is one `--opt=value` item."""
    extra: list[str] = []
    if fields:
        extra = [
            f"--name={fields.name}",
            *(f"--origin={origin}" for origin in fields.origins),
            f"--confirm={fields.confirm}",
        ]
    return tool_argv("vault", "vault", "dialog", kind, credential_id, *extra, VIA)


def outcome_words(reason: str, credential_id: str, name: str) -> str:
    """The plain words for a reply reason."""
    return WORDS[reason].format(label=name or credential_id, id=credential_id)


def _parse(line: str, code: int) -> DialogOutcome:
    """The reply line as an outcome. Raises VaultNoAnswer for anything unexpected."""
    try:
        fields = json.loads(line)
        reason, ok, credential_id, name = (fields[k] for k in ("reason", "ok", "id", "name"))
    except (ValueError, KeyError, TypeError):
        raise VaultNoAnswer("the vault didn't answer") from None
    is_good = (
        isinstance(reason, str)
        and reason in WORDS
        and isinstance(ok, bool)
        and ok is (reason in OK_REASONS)
        and ok is (code == 0)
        and isinstance(credential_id, str)
        and (credential_id == "" or ID_PATTERN.fullmatch(credential_id) is not None)
        and isinstance(name, str)
        and len(name) <= MAX_NAME_CHARS
    )
    if not is_good:
        raise VaultNoAnswer("the vault didn't answer")
    name = clean_text(name, MAX_NAME_CHARS)
    return DialogOutcome(
        ok, reason, outcome_words(reason, credential_id, name), credential_id, name
    )


async def run_vault_dialog(argv: list[str]) -> DialogOutcome:
    """Run the vault dialog command and read its reply.

    Raises:
        VaultNoAnswer: It timed out, didn't start, or printed no valid reply line.
    """
    try:
        result = await run_tool_cli(argv, timeout_s=VAULT_DIALOG_TIMEOUT_S, ends_group=True)
    except ToolReadError:
        raise VaultNoAnswer("the vault didn't answer") from None
    return _parse(last_line(result.stdout), result.code)
