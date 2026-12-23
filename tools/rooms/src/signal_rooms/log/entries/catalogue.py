"""The log's op catalogue: one place that validates any entry body against its op's schema."""

from collections.abc import Mapping
from typing import Any

from signal_rooms.checks import CheckError, check_object, int_field, nullable
from signal_rooms.log.entries import dm_ops, membership_ops, owner_ops, role_ops
from signal_rooms.log.entries.fields import ANY, HASH
from signal_rooms.log.entries.op_schema import EntryError, EntryHeader, OpSchema

ENVELOPE = {
    "room": nullable(HASH),
    "parent": nullable(HASH),
    "seq": int_field(1),
    "ts": int_field(0),
    "op": ANY,
}


def _merge() -> dict[str, OpSchema]:
    merged: dict[str, OpSchema] = {}
    for module in (membership_ops, role_ops, owner_ops, dm_ops):
        clash = merged.keys() & module.OPS.keys()
        assert not clash, f"duplicate ops: {sorted(clash)}"
        merged.update(module.OPS)
    return merged


OPS: Mapping[str, OpSchema] = _merge()


def _envelope_problem(body: dict) -> str | None:
    """create starts the log (no room, no parent, seq 1); every other op sits inside it."""
    if body["op"] == "create":
        if body["room"] is not None or body["parent"] is not None or body["seq"] != 1:
            return "create must have no room, no parent and seq 1"
    elif body["room"] is None or body["parent"] is None:
        return "needs a room and a parent"
    return None


def validate_entry(body: object) -> dict:
    """Check a log entry body and return it.

    Raises:
        EntryError: unknown op, a bad or extra field, or a broken envelope or cross-field rule.
    """
    op = body.get("op") if isinstance(body, dict) else None
    if not isinstance(op, str) or op not in OPS:
        raise EntryError(f"unknown op: {op!r}")
    schema = OPS[op]
    try:
        checked = check_object(
            body, {**ENVELOPE, **schema.required}, schema.optional, what=f"{op} entry"
        )
    except CheckError as error:
        raise EntryError(str(error)) from error
    problem = _envelope_problem(checked) or (schema.rule(checked) if schema.rule else None)
    if problem:
        raise EntryError(f"{op} entry: {problem}")
    return checked


def make_entry_body(op: str, header: EntryHeader, fields: Mapping[str, Any]) -> dict:
    """Build an entry body from its header and op fields, validated.

    Raises:
        EntryError: the result isn't a valid entry.
    """
    body = {
        **fields,
        "room": header.room,
        "parent": header.parent,
        "seq": header.seq,
        "ts": header.ts,
        "op": op,
    }
    return validate_entry(body)
