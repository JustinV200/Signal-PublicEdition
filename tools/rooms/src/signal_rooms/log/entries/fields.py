"""Field checks and cross-field rules shared by the log op schemas."""

from signal_rooms.checks import (
    b64_field,
    hex_field,
    int_field,
    key_field,
    list_field,
    nullable,
    object_field,
    one_of,
    text_field,
)

# An invite or code lives at most a day, counted from the entry's own ts.
MAX_EXPIRY_S = 24 * 3600

HASH = hex_field()  # a sha256 entry or record hash
KEY = key_field()  # an Ed25519 public key: identity, pass or recovery
MAX_BESIDE = 512
BESIDE = list_field(HASH, MAX_BESIDE, unique=True)  # see log/recovery/voided.py
NODE = key_field()  # an iroh endpoint id (the device's Ed25519 public key)
NAME = text_field(64)
PASS_SIG = b64_field(64, exact_bytes=64)  # a join pass signature (log/rules/join_pass.py)
MODE = one_of("full_trust", "secure", "read_only_agent", "chat_only")
GRANT_NAMES = ("invite", "approve_joins", "settings", "shared_files")
POWER_NAMES = ("invite", "shared_files", "clear")
GRANT = one_of(*GRANT_NAMES)
POWER = one_of(*POWER_NAMES)
MODEL = text_field(64, r"[A-Za-z0-9][A-Za-z0-9._:-]*")

_RECOVERY_KEY_FIELDS = {"alg": one_of("ed25519"), "v": int_field(1, 1), "public_key": KEY}
RECOVERY_KEY = object_field(_RECOVERY_KEY_FIELDS)
# What the signature covers is the recovery module's business (U09); here it is only a shape.
RECOVERY_SIG = object_field({**_RECOVERY_KEY_FIELDS, "sig": b64_field(64, exact_bytes=64)})

# A key that only points at a member already in the log: shape only. It introduces no key, and a
# payer's lists hold up to 512, too many to run the curve check on (checks/keys.py).
MEMBER_REF = hex_field()

PAYER = object_field(
    {
        "runs_on": one_of("asker", "owner", "member"),
        "member": nullable(MEMBER_REF),
        "include": list_field(MEMBER_REF, 256, unique=True),
        "exclude": list_field(MEMBER_REF, 256, unique=True),
    }
)


def ANY(value: object) -> str | None:  # noqa: N802 - named like the other checks
    """Accept anything (the op's rule narrows it)."""
    return None


def expiry_rule(body: dict) -> str | None:
    """`expires` must fall after the entry's ts and within MAX_EXPIRY_S of it."""
    if not body["ts"] < body["expires"] <= body["ts"] + MAX_EXPIRY_S:
        return "expires: must be after ts and at most 24 hours later"
    return None


def cut_off_rule(body: dict) -> str | None:
    """`last_aseq` and `last_item` are both null (nothing posted) or both set."""
    if (body["last_aseq"] is None) != (body["last_item"] is None):
        return "last_aseq and last_item must both be set or both be null"
    return None


def payer_rule(value: dict) -> str | None:
    """A payer's `member` is set exactly when it runs on a member."""
    if (value["member"] is not None) != (value["runs_on"] == "member"):
        return "member must be set exactly when runs_on is member"
    return None
