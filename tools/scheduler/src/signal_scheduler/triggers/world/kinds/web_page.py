"""The web page trigger: a public https page's text changes.

  {"kind": "web", "url": "https://example.com/status", "every_minutes": 30}

The page comes through the guarded fetcher (web/: https only, public addresses only,
each hop's real address checked, size and time capped). Its readable text is hashed and
compared with the last check's hash; a change fires once (the first check is a
baseline). The event carries the start of the new text, framed as untrusted.
"""

import hashlib
import json
from urllib.parse import urlsplit

from signal_scheduler.checks import CheckContext, Errors
from signal_scheduler.triggers import TriggerKind, poll_every
from signal_scheduler.triggers.world.common import check_spec, track_state
from signal_scheduler.triggers.world.event import Event, make_event
from signal_scheduler.triggers.world.hook import as_kind_poll
from signal_scheduler.triggers.world.sources import Sources
from signal_scheduler.triggers.world.web import WebRefused, check_url, fetch_page, page_text

FIELDS = {"url"}
MAX_EXCERPT_CHARS = 3000


def validate(spec: dict, ctx: CheckContext) -> Errors:
    """Field errors for a web trigger (what a URL can say without a lookup; the address
    checks happen on every fetch)."""
    errors = check_spec(spec, FIELDS, ctx)
    try:
        check_url(spec.get("url"))
    except WebRefused as error:
        errors["url"] = str(error)
    return errors


def describe(spec: dict) -> str:
    """'The page "https://example.com/" changes'."""
    return f"The page {json.dumps(spec['url'])} changes"


def poll(spec: dict, memory: dict | None, sources: Sources) -> tuple[dict, Event | None]:
    """Fetch the page and compare its text's hash.

    Raises:
        WorldError: The fetch was refused or failed (WebRefused is one).
    """
    final_url, response = fetch_page(spec["url"], sources.web)
    text = page_text(response.body, response.content_type)
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    has_changed, memory = track_state(digest, memory)
    if not has_changed:
        return memory, None
    data = {"source": "web", "url": final_url, "text": text[:MAX_EXCERPT_CHARS]}
    return memory, make_event("A watched page changed:", urlsplit(spec["url"]).hostname, data)


KIND = TriggerKind(
    name="web",
    validate=validate,
    describe=describe,
    checked=poll_every,
    poll=as_kind_poll(poll),
)
