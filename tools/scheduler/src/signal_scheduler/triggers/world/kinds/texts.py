"""The text trigger: a text from a chosen contact, or one matching words, from rcs's archive.

  {"kind": "text", "words": "pickup", "contact": "Mom", "every_minutes": 10}

Give `words`, `contact` or both. With words, `rcs search` (full-text) finds matches,
kept to the contact's conversation when one is named. With only a contact, `rcs
conversations` finds the conversation by name and `rcs read` its latest texts. The owner's
own texts never fire, and rcs already hides the owner channel. rcs prints its results
inside its untrusted_sms_content frame; only the JSON inside is read.
"""

import json

from signal_scheduler.checks import CheckContext, Errors, check_text
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import (
    WorldError,
    check_spec,
    framed_json,
    track_new_ids,
)
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"words", "contact"}
SMS_TAG = "untrusted_sms_content"
MAX_WORDS_CHARS = 500
MAX_CONTACT_CHARS = 100
MATCH_LIMIT = "20"
CONVERSATION_LIMIT = "50"
READ_LIMIT = "10"


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a text trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    if "words" not in spec and "contact" not in spec:
        errors["words"] = "Give words to match, a contact, or both."
    for field, cap in (("words", MAX_WORDS_CHARS), ("contact", MAX_CONTACT_CHARS)):
        error = check_text(spec[field], cap) if field in spec else None
        if error:
            errors[field] = error
    return errors


def describe(spec: dict) -> str:
    """'A text from "Mom" matching "pickup"'."""
    parts = ["A text"]
    if "contact" in spec:
        parts.append(f"from {json.dumps(spec['contact'])}")
    if "words" in spec:
        parts.append(f"matching {json.dumps(spec['words'])}")
    return " ".join(parts)


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check for new texts.

    Raises:
        WorldError: rcs failed or printed something unexpected.
    """
    texts = _search(spec, sources) if "words" in spec else _contact_texts(spec, sources)
    fresh, memory = track_new_ids([text["id"] for text in texts], memory)
    if not fresh:
        return memory, None
    new = [text for text in texts if text["id"] in fresh]
    data = {"source": "text", "texts": new}
    return memory, make_event("New text from", new[0]["from"], data)


def _search(spec: dict, sources: Sources) -> list[dict]:
    args = ["search", "--limit", MATCH_LIMIT, "--", spec["words"]]
    found = _rows(sources, args, "matches")
    contact = spec.get("contact", "").casefold()
    return [
        _text(hit.get("message_id"), hit.get("conversation_name"), hit)
        for hit in found
        if not hit.get("is_me")
        and (not contact or str(hit.get("conversation_name", "")).casefold() == contact)
    ]


def _contact_texts(spec: dict, sources: Sources) -> list[dict]:
    listed = _rows(sources, ["conversations", "--limit", CONVERSATION_LIMIT], "conversations")
    contact = spec["contact"].casefold()
    ids = [row.get("id") for row in listed if str(row.get("name", "")).casefold() == contact]
    if not ids or not isinstance(ids[0], str):
        return []
    messages = _rows(sources, ["read", "--limit", READ_LIMIT, "--", ids[0]], "messages")
    return [
        _text(message.get("id"), message.get("sender"), message)
        for message in messages
        if not message.get("is_me")
    ]


def _rows(sources: Sources, args: list[str], key: str) -> list[dict]:
    data = framed_json(sources.run_tool("rcs", args), SMS_TAG, f"rcs {args[0]}")
    rows = data.get(key) if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise WorldError(f"rcs {args[0]} printed an unexpected shape")
    return [row for row in rows if isinstance(row, dict)]


def _text(text_id: object, sender: object, row: dict) -> dict:
    return {"id": str(text_id), "from": sender, "time": row.get("time"), "text": row.get("text")}


KIND = TriggerKind(
    name="text",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
