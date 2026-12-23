"""The drop policy (D126): which item types a mode may hold, and the stub that replaces the rest.

Part of sync/. One table decides both sides. The receiver stubs what its own mode doesn't
allow; the sender stubs what the requester's mode doesn't allow. A stub is the signed record
alone, so the chain stays whole and the fields can be fetched after an opt-in.
"""

from signal_rooms.content import TYPE_MIN_MODE
from signal_rooms.log.rules import mode_allows


def allows(item_type: object, mode: str | None) -> bool:
    """Whether `mode` may hold the fields of `item_type` (no mode, or an odd type, means no)."""
    if not isinstance(item_type, str) or item_type not in TYPE_MIN_MODE:
        return False
    return mode_allows(mode, TYPE_MIN_MODE[item_type])


def bundle_type(bundle: dict) -> object:
    """The item type named by a `{record, fields?}` bundle (None when the shape is odd)."""
    record = bundle.get("record")
    body = record.get("body") if isinstance(record, dict) else None
    return body.get("type") if isinstance(body, dict) else None


def for_requester(bundle: dict, mode: str | None) -> dict:
    """The bundle as `mode` may see it: unchanged if allowed, else the record alone (a stub)."""
    if allows(bundle_type(bundle), mode):
        return bundle
    return {"record": bundle["record"]}
