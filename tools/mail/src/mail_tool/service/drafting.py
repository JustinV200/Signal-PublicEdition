"""save_draft: store a draft in Gmail, threaded if it's a reply, with or without attachments.

A draft with attachments goes to Gmail's upload endpoint (GmailClient.upload);
one without goes as the JSON `raw` field, as before. Both carry the thread id
when the draft replies to a message.
"""

from dataclasses import replace
from typing import Any

from mail_tool.config import UploadSettings
from mail_tool.files import read_attachments
from mail_tool.gmail import (
    DraftAttachment,
    DraftContent,
    GmailClient,
    as_reply,
    checked_id,
    draft_bytes,
    encode_draft,
    header_map,
)


def with_attachments(
    content: DraftContent, paths: tuple[str, ...], settings: UploadSettings
) -> DraftContent:
    """The draft with each file in `paths` checked and read once (files.read_attachments).

    Raises:
        FileRefused: A file breaks an [uploads] rule.
    """
    files = read_attachments(paths, settings)
    return replace(content, attachments=tuple(DraftAttachment(*file) for file in files))


def save_draft(
    client: GmailClient, content: DraftContent, reply_to_message_id: str | None
) -> dict[str, Any]:
    """Create the draft; a reply gets the original's thread id and reply headers.

    Returns:
        {"draft_id", "message_id", "thread_id"}.

    Raises:
        MailError: An invalid id, line breaks in headers, or as GmailClient.get()/post().
    """
    message: dict[str, Any] = {}
    if reply_to_message_id:
        path = f"messages/{checked_id(reply_to_message_id, 'message')}"
        original = client.get(path, {"format": "metadata"})
        content = as_reply(content, header_map(original.get("payload") or {}))
        message["threadId"] = original.get("threadId")
    if content.attachments:
        draft = client.upload("drafts", {"message": message}, draft_bytes(content))
    else:
        message["raw"] = encode_draft(content)
        draft = client.post("drafts", {"message": message})
    saved = draft.get("message") or {}
    return {
        "draft_id": draft.get("id"),
        "message_id": saved.get("id"),
        "thread_id": saved.get("threadId"),
    }
