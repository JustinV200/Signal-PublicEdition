"""Schemas for the join, invite, code, kick and leave ops (spec 7.7)."""

from signal_rooms.checks import int_field, nullable
from signal_rooms.log.entries.fields import (
    BESIDE,
    HASH,
    KEY,
    MODE,
    NAME,
    NODE,
    PASS_SIG,
    RECOVERY_SIG,
    cut_off_rule,
    expiry_rule,
)
from signal_rooms.log.entries.op_schema import OpSchema

__all__ = ["OPS"]

_REQUEST = {"request": HASH}  # a join_request or invite_accept entry

OPS: dict[str, OpSchema] = {
    # The joiner is the record's author, so there is no joiner field to disagree with it.
    # `mode` is the mode of the summary the joiner confirmed (also in `invite_accept`).
    "join_request": OpSchema(
        {
            "endpoint": NODE,
            "name": NAME,
            "summary": HASH,
            "mode": MODE,
            "via": HASH,
            "pass_sig": PASS_SIG,
        }
    ),
    "approve": OpSchema(_REQUEST),
    "deny": OpSchema(_REQUEST),
    "override": OpSchema(_REQUEST),
    # `pass_key` is the public half of the key that signs this invite's join passes.
    "invite": OpSchema(
        {"invitee": KEY, "name": NAME, "expires": int_field(), "pass_key": KEY},
        rule=expiry_rule,
    ),
    "invite_accept": OpSchema(
        {
            "invite": HASH,
            "endpoint": NODE,
            "name": NAME,
            "summary": HASH,
            "mode": MODE,
            "pass_sig": PASS_SIG,
        }
    ),
    # `code` is the sha256 of the code's public part; `pass_key` signs this code's join passes.
    "code_create": OpSchema(
        {"code": HASH, "expires": int_field(), "pass_key": KEY}, rule=expiry_rule
    ),
    "code_revoke": OpSchema({"code_entry": HASH}),
    "kick": OpSchema(
        {"member": KEY, "last_aseq": nullable(int_field()), "last_item": nullable(HASH)},
        rule=cut_off_rule,
    ),
    # An owner entry that reverses a kick of `member`. `endpoint` re-binds the device the member
    # had before the kick; without it the member has no bound node and can't even rebind.
    "reinstate": OpSchema({"member": KEY}, optional={"endpoint": NODE}),
    # Like a kick, a leave records the last item the leaver's key posted that the leaver had
    # (null when nothing was posted), so a departed key can't keep posting under an old head.
    # Only an owner's leave carries the recovery signature.
    "leave": OpSchema(
        {"last_aseq": nullable(int_field()), "last_item": nullable(HASH)},
        optional={"recovery_sig": RECOVERY_SIG, "beside": BESIDE},
        rule=cut_off_rule,
    ),
    "device_rebind": OpSchema({"endpoint": NODE}),
}
