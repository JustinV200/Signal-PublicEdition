"""What the vault's own login window is asked, and what it answers (add and change-password)."""

from dataclasses import dataclass

from vault.secret import Secret

MODE_ADD = "add"
MODE_PASSWORD = "password"
OUTCOME_SAVED = "saved"
OUTCOME_CANCELLED = "cancelled"
OUTCOME_TIMED_OUT = "timed_out"
VIA_PAGE = "page"
VIA_AGENT = "agent"
VIAS = ("", VIA_PAGE, VIA_AGENT)
LOGIN_DIALOG_TIMEOUT_S = 180


@dataclass(frozen=True)
class LoginDialogRequest:
    """Everything the window shows read-only, plus its mode.

    Attributes:
        mode: MODE_ADD or MODE_PASSWORD.
        credential_id: The login's id.
        name: The display name.
        origins: The exact https origins it may be filled on.
        is_never_confirm: True for the "fill without asking" policy.
        via: One of VIAS: who asked.
        warning: Excluded account category ("email", ...), add mode only.
        username_hint: Password mode: the stored hint, shown as "now: j***@x.com".
        timeout_s: Seconds before the window closes itself.
    """

    mode: str
    credential_id: str
    name: str
    origins: tuple[str, ...]
    is_never_confirm: bool
    via: str
    warning: str | None = None
    username_hint: str = ""
    timeout_s: int = LOGIN_DIALOG_TIMEOUT_S


@dataclass(frozen=True)
class LoginDialogResult:
    """The owner's answer. Values are `Secret`s so a repr or log can never show them.

    Attributes:
        outcome: OUTCOME_SAVED, OUTCOME_CANCELLED or OUTCOME_TIMED_OUT.
        username: Add: always set when saved ("" allowed). Password mode: None means keep.
        password: Set when saved.
    """

    outcome: str
    username: Secret | None = None
    password: Secret | None = None
