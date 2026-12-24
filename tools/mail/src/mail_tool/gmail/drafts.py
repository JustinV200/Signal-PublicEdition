"""Draft MIME: build the RFC 2822 message Gmail's drafts.create wants, with reply headers
and attachments.

A draft with attachments is multipart/mixed: the text body first, then one
base64 part per file with its Content-Type and file name. Gmail only files a
draft into a thread when it has the thread id, In-Reply-To and References
pointing at the original, and a matching subject. Gmail fills in From itself. A draft
with an `html` body (only the self-only send sets one) is multipart/alternative: the
plain text first, then the HTML.
"""

import base64
from dataclasses import dataclass, replace
from email.message import EmailMessage
from typing import NamedTuple

from mail_tool.errors import MailError

REPLY_PREFIX = "Re: "
FALLBACK_MIME = ("application", "octet-stream")


class DraftAttachment(NamedTuple):
    """One file to attach: its name, bytes and MIME type ("type/subtype")."""

    name: str
    data: bytes
    mime: str


@dataclass(frozen=True)
class DraftContent:
    """What goes into a draft. in_reply_to/references are set only for replies."""

    to: str
    subject: str
    body: str
    in_reply_to: str = ""
    references: str = ""
    attachments: tuple[DraftAttachment, ...] = ()
    html: str = ""


def as_reply(content: DraftContent, original_headers: dict[str, str]) -> DraftContent:
    """Add reply headers taken from the original message.

    Args:
        content: The draft as the caller wrote it. An empty subject becomes "Re: <original>".
        original_headers: header_map() of the message being replied to.

    Returns:
        The draft with In-Reply-To, References and (if empty) the subject filled in.
    """
    message_id = original_headers.get("message-id", "").strip()
    earlier = original_headers.get("references", "").strip()
    references = f"{earlier} {message_id}".strip() if message_id else earlier
    subject = content.subject.strip() or _reply_subject(original_headers.get("subject", ""))
    return replace(content, subject=subject, in_reply_to=message_id, references=references)


def encode_draft(content: DraftContent) -> str:
    """The draft as a base64url RFC 2822 message (Gmail's `raw` field).

    Raises:
        MailError: A header (to, subject) contains a line break.
    """
    return base64.urlsafe_b64encode(draft_bytes(content)).decode("ascii")


def draft_bytes(content: DraftContent) -> bytes:
    """The draft as RFC 2822 bytes, attachments included (what Gmail's upload endpoint takes).

    Raises:
        MailError: A header (to, subject) contains a line break.
    """
    message = EmailMessage()
    try:
        message["To"] = content.to
        message["Subject"] = content.subject
        if content.in_reply_to:
            message["In-Reply-To"] = content.in_reply_to
        if content.references:
            message["References"] = content.references
    except ValueError:
        # The email package refuses CR/LF in headers, which would let text inject new headers.
        raise MailError("`to` and `subject` can't contain line breaks.") from None
    message.set_content(content.body)
    if content.html:
        message.add_alternative(content.html, subtype="html")
    for attachment in content.attachments:
        maintype, _, subtype = attachment.mime.partition("/")
        maintype, subtype = (maintype, subtype) if subtype else FALLBACK_MIME
        message.add_attachment(
            attachment.data, maintype=maintype, subtype=subtype, filename=attachment.name
        )
    return message.as_bytes()


def _reply_subject(original: str) -> str:
    """'Re: <original>' unless it already starts with Re:."""
    original = original.strip()
    return original if original.lower().startswith("re:") else REPLY_PREFIX + original
