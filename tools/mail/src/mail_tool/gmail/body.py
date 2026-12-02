"""extract_content: a Gmail message payload's readable body text and its attachment list.

Walks the MIME tree. The first text/plain part wins; with none, the first
text/html part is converted to text. Any part with a file name, and any other
leaf part that isn't text/plain or text/html (shown as "(unnamed)"), is listed
as an attachment (name, type, size, part id) and never downloaded, so a
nameless part can't ride along unseen in the send dialog. find_attachment
looks one up again by its part id: Gmail's own attachmentId changes on every
fetch, while the part id ("1", "0.2") stays the same.
"""

import base64
import binascii
import re
from dataclasses import dataclass, field
from email.message import Message
from typing import Any

from mail_tool.errors import GmailError, GmailNotFound
from mail_tool.gmail.headers import header_map
from mail_tool.gmail.html_text import html_to_text

DEFAULT_CHARSET = "utf-8"
UNNAMED_ATTACHMENT = "(unnamed)"
MULTIPART_PREFIX = "multipart/"
# Gmail part ids are dotted numbers; the top-level payload's is "".
_PART_ID_PATTERN = re.compile(r"[0-9.]{0,32}")


@dataclass(frozen=True)
class Attachment:
    """One attachment's metadata (the bytes are never fetched here).

    Attributes:
        part_id: Gmail's MIME part id, stable across fetches; mail_attachment takes it.
        gmail_id: Gmail's attachmentId for this fetch only ("" when the data is inline).
        inline_data: The base64url data when Gmail put it in the part itself.
    """

    filename: str
    mime_type: str
    size: int
    part_id: str = ""
    gmail_id: str = ""
    inline_data: str = ""


@dataclass(frozen=True)
class MessageContent:
    """A message's body as plain text, plus its attachments."""

    text: str
    attachments: list[Attachment]


@dataclass
class _Found:
    plain: list[str] = field(default_factory=list)
    html: list[str] = field(default_factory=list)
    attachments: list[Attachment] = field(default_factory=list)


def extract_content(payload: dict[str, Any]) -> MessageContent:
    """Pick the body text and list attachments.

    Args:
        payload: message["payload"] from a format=full Gmail message or draft.

    Returns:
        The content; text is "" when the message has no text part.
    """
    found = _Found()
    _walk(payload, found)
    if found.plain:
        text = found.plain[0]
    elif found.html:
        text = html_to_text(found.html[0])
    else:
        text = ""
    return MessageContent(text=text.strip(), attachments=found.attachments)


def _walk(part: object, found: _Found) -> None:
    """Visit one MIME part and its children depth-first, in order."""
    if not isinstance(part, dict):
        return
    mime_type = str(part.get("mimeType", "")).lower()
    body = part.get("body") if isinstance(part.get("body"), dict) else {}
    if part.get("filename"):
        found.attachments.append(_attachment(part, mime_type, body))
        return
    # shortcut: a text part Gmail stored out of line (body.attachmentId, no data) reads as
    # empty; fetch it via messages.attachments.get if huge plain-text mail ever matters.
    children = part.get("parts") or []
    if mime_type == "text/plain":
        found.plain.append(_decode_text(part, body))
    elif mime_type == "text/html":
        found.html.append(_decode_text(part, body))
    elif not children and mime_type and not mime_type.startswith(MULTIPART_PREFIX):
        found.attachments.append(_attachment(part, mime_type, body))  # a nameless leaf
    for child in children:
        _walk(child, found)


def find_attachment(payload: dict[str, Any], part_id: str) -> Attachment:
    """The attachment whose part id is `part_id`.

    Raises:
        GmailError: part_id isn't a Gmail part id.
        GmailNotFound: The message has no attachment with that part id.
    """
    if not _PART_ID_PATTERN.fullmatch(part_id):
        raise GmailError(f"Invalid attachment id {part_id[:32]!r}; use one from mail_read.")
    for attachment in extract_content(payload).attachments:
        if attachment.part_id == part_id:
            return attachment
    raise GmailNotFound("That message has no attachment with this id; use one from mail_read.")


def decode_base64url(data: str) -> bytes:
    """Decode Gmail's base64url data (padding optional).

    Raises:
        GmailError: It isn't valid base64url.
    """
    try:
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        raise GmailError("Gmail sent attachment data that couldn't be decoded.") from None


def _attachment(part: dict[str, Any], mime_type: str, body: dict[str, Any]) -> Attachment:
    """One attachment part's metadata."""
    size = body.get("size", 0)
    return Attachment(
        filename=str(part.get("filename") or UNNAMED_ATTACHMENT),
        mime_type=mime_type,
        size=size if isinstance(size, int) else 0,
        part_id=str(part.get("partId", "")),
        gmail_id=str(body.get("attachmentId", "")),
        inline_data=str(body.get("data", "")),
    )


def _decode_text(part: dict[str, Any], body: dict[str, Any]) -> str:
    """Decode a text part's base64url data with its declared charset."""
    data = str(body.get("data", ""))
    try:
        raw = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
    except (binascii.Error, ValueError):
        return "[this part's data couldn't be decoded]"
    charset = _charset(part) or DEFAULT_CHARSET
    try:
        return raw.decode(charset, errors="replace")
    except LookupError:  # an unknown charset name in the header
        return raw.decode(DEFAULT_CHARSET, errors="replace")


def _charset(part: dict[str, Any]) -> str | None:
    """The charset parameter of the part's Content-Type header, if any."""
    content_type = header_map(part).get("content-type")
    if not content_type:
        return None
    holder = Message()
    holder["Content-Type"] = content_type
    return holder.get_content_charset()
