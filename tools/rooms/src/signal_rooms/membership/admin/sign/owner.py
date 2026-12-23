"""Transfer and step-down: owner ops that need the recovery code.

Part of membership/admin/sign. The code is typed by the owner each time, never stored here.
"""

from collections.abc import Callable

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from signal_rooms.log.recovery import RecoveryCodeError, derive_recovery_key, sign_recovery
from signal_rooms.membership.admin.deps import LOST_CODE_TEXT, AdminDeps, AdminError, sign

BAD_CODE_TEXT = "That isn't a recovery code. It is 24 letters and digits."


def recovery_private_key(code: str | None) -> Ed25519PrivateKey:
    """The recovery signing key of a typed `code`.

    Raises:
        AdminError: no code given (LOST_CODE_TEXT), or the text isn't a recovery code.
    """
    if code is None or not code.strip():
        raise AdminError(LOST_CODE_TEXT)
    try:
        return derive_recovery_key(code)
    except RecoveryCodeError as error:
        raise AdminError(BAD_CODE_TEXT) from error


def recovery_finish(code: str | None, author: str) -> Callable[[dict], dict]:
    """A `finish` that adds the recovery signature of `code` to an entry by `author`.

    Raises:
        AdminError: no code given (LOST_CODE_TEXT), or the text isn't a recovery code.
    """
    key = recovery_private_key(code)
    return lambda body: {**body, "recovery_sig": sign_recovery(key, author, body)}


def transfer(
    deps: AdminDeps, room_id: str, to: str, stay_manager: bool, recovery_code: str | None
) -> dict:
    """Hand ownership to member `to`; the old owner may stay on as a manager."""
    finish = recovery_finish(recovery_code, deps.identity.identity_public_key)
    fields = {"to": to, "stay_manager": stay_manager}
    return sign(deps, room_id, "transfer", fields, finish=finish)


def step_down(deps: AdminDeps, room_id: str, stay_manager: bool, recovery_code: str | None) -> dict:
    """Give up ownership to the member the rules pick (the longest-standing manager or member)."""
    finish = recovery_finish(recovery_code, deps.identity.identity_public_key)
    return sign(deps, room_id, "step_down", {"stay_manager": stay_manager}, finish=finish)
