"""Public API of mail_tool.gmail: the Gmail REST client and message parsing helpers.

Nothing here knows about accounts on disk or untrusted-content wrapping; the
service package combines this with auth.
"""

from mail_tool.gmail.body import (
    Attachment,
    MessageContent,
    decode_base64url,
    extract_content,
    find_attachment,
)
from mail_tool.gmail.client import (
    API_BASE,
    ATTACHMENT_KIND,
    UPLOAD_BASE,
    GmailClient,
    HttpSession,
    checked_id,
)
from mail_tool.gmail.drafts import (
    DraftAttachment,
    DraftContent,
    as_reply,
    draft_bytes,
    encode_draft,
)
from mail_tool.gmail.headers import header_map, header_values
from mail_tool.gmail.html_text import html_to_text
from mail_tool.gmail.quotes import strip_quoted

__all__ = [
    "API_BASE",
    "ATTACHMENT_KIND",
    "UPLOAD_BASE",
    "Attachment",
    "DraftAttachment",
    "DraftContent",
    "GmailClient",
    "HttpSession",
    "MessageContent",
    "as_reply",
    "checked_id",
    "decode_base64url",
    "draft_bytes",
    "encode_draft",
    "extract_content",
    "find_attachment",
    "header_map",
    "header_values",
    "html_to_text",
    "strip_quoted",
]
