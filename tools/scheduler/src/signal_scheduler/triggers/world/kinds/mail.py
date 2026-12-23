"""The mail trigger: new mail matching a Gmail search, through `mail search` (JSON).

  {"kind": "mail", "account": "personal", "query": "from:bank is:unread", "every_minutes": 10}

Each check lists the newest matches and fires once for the ids not seen before (the
first check is a baseline). The search words go after `--`, so a query starting with
"-" is a query, never an option.
"""

import json
import re

from signal_scheduler.checks import CheckContext, Errors, check_text
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import (
    WorldError,
    check_spec,
    parse_json_output,
    track_new_ids,
)
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources

FIELDS = {"account", "query"}
ACCOUNT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+@-]{0,99}")
MAX_QUERY_CHARS = 500
SEARCH_MAX = "20"
# mail wraps every sender and subject in this tag pair (mail_tool/service/untrusted.py).
MAIL_TAGS = ("<untrusted_email_content>", "</untrusted_email_content>")
KEPT_FIELDS = ("id", "from", "subject", "date", "snippet")


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a mail trigger."""
    errors = check_spec(spec, FIELDS, ctx)
    account = spec.get("account")
    if not isinstance(account, str) or not ACCOUNT.fullmatch(account):
        errors["account"] = "Give the account's alias or address, such as personal."
    error = check_text(spec.get("query"), MAX_QUERY_CHARS)
    if error:
        errors["query"] = error
    return errors


def describe(spec: dict) -> str:
    """'New mail in personal matching "from:bank"'."""
    return f"New mail in {spec['account']} matching {json.dumps(spec['query'])}"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Check for new matches.

    Raises:
        WorldError: The search failed or printed something unexpected.
    """
    args = ["search", "--max", SEARCH_MAX, "--", spec["account"], spec["query"]]
    found = parse_json_output(sources.run_tool("mail", args), "mail search")
    if not isinstance(found, list) or not all(_is_message(item) for item in found):
        raise WorldError("mail search printed an unexpected shape")
    fresh, memory = track_new_ids([item["id"] for item in found], memory)
    if not fresh:
        return memory, None
    messages = [
        {key: item.get(key) for key in KEPT_FIELDS} for item in found if item["id"] in fresh
    ]
    data = {"source": "mail", "account": spec["account"], "messages": messages}
    return memory, make_event("New mail from", sender_name(messages[0]["from"]), data)


def sender_name(sender: object) -> str:
    """The display name (or address) from mail's wrapped From value."""
    text = str(sender or "")
    for tag in MAIL_TAGS:
        text = text.replace(tag, "")
    name = text.split("<", 1)[0].strip()
    return name or text


def _is_message(item: object) -> bool:
    return isinstance(item, dict) and isinstance(item.get("id"), str)


KIND = TriggerKind(
    name="mail",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
