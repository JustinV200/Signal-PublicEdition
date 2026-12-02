"""save_attachment: fetch one received attachment and save it into the downloads folder.

The attachment is found again by its part id (the attachment_id mail_read
shows). Before anything is fetched, its name's extension is checked against
the [downloads] extensions allowlist, and its size against max_mb. The decoded
bytes are checked against max_mb again, then written to a new file that never
replaces another. The file is never opened or run. The saved name is neutral
(attachment-<message id>-<part id>.<ext>), so the returned path holds no sender
text; the sender's name comes back only wrapped as untrusted email content.
"""

from typing import Any

from mail_tool.config import DownloadSettings, resolve_tool_path
from mail_tool.errors import FileRefused, MailError
from mail_tool.files import BYTES_PER_MB, allowed_suffix, safe_file_name, save_new_file
from mail_tool.gmail import (
    ATTACHMENT_KIND,
    Attachment,
    GmailClient,
    checked_id,
    decode_base64url,
    find_attachment,
)
from mail_tool.service.untrusted import wrap_untrusted

# The message id part of a saved name; Gmail ids are 16 hex characters.
SHOWN_MESSAGE_ID_CHARS = 16
NO_DATA = "refused: Gmail has no data for that attachment"
TOO_BIG = "refused: the attachment is over the [downloads] max_mb limit ({max_mb:g} MB)"


def save_attachment(
    client: GmailClient, message_id: str, part_id: str, settings: DownloadSettings
) -> dict[str, Any]:
    """Save one attachment of a message.

    Args:
        client: The account's Gmail client.
        message_id: The message's id.
        part_id: The attachment_id from mail_read / mail_thread.
        settings: The [downloads] settings.

    Returns:
        {"path", "size", "original_name"}; original_name is wrapped untrusted text.

    Raises:
        FileRefused: A type not on the allowlist, no data, too big, or no free name.
        MailError: An invalid id, a missing attachment, an unwritable downloads
            folder, or as GmailClient.get().
    """
    message_id = checked_id(message_id, "message")
    message = client.get(f"messages/{message_id}", {"format": "full"})
    attachment = find_attachment(message.get("payload") or {}, part_id)
    suffix = allowed_suffix(safe_file_name(attachment.filename), settings.extensions)
    data = _checked_data(client, message_id, attachment, int(settings.max_mb * BYTES_PER_MB))
    try:
        folder = resolve_tool_path(settings.folder)
        path = save_new_file(folder, _neutral_name(message_id, attachment.part_id, suffix), data)
    except OSError as error:
        raise MailError(f"Couldn't write the downloads folder ({type(error).__name__}).") from None
    return {
        "path": str(path),
        "size": len(data),
        "original_name": wrap_untrusted(attachment.filename),
    }


def _checked_data(
    client: GmailClient, message_id: str, attachment: Attachment, max_bytes: int
) -> bytes:
    """The attachment's bytes, refused if it has none or is over max_bytes (before and after).

    Raises:
        FileRefused: NO_DATA, or TOO_BIG.
    """
    if not attachment.inline_data and not attachment.gmail_id:
        raise FileRefused(NO_DATA)
    too_big = TOO_BIG.format(max_mb=max_bytes / BYTES_PER_MB)
    if attachment.size > max_bytes:
        raise FileRefused(too_big)
    data = _fetch_data(client, message_id, attachment)
    if len(data) > max_bytes:  # Gmail's size field and the data disagree
        raise FileRefused(too_big)
    return data


def _neutral_name(message_id: str, part_id: str, suffix: str) -> str:
    """attachment-<message id>-<part id><suffix>: checked Gmail ids, never sender text."""
    part = part_id.replace(".", "-") or "0"
    return f"attachment-{message_id[:SHOWN_MESSAGE_ID_CHARS]}-{part}{suffix}"


def _fetch_data(client: GmailClient, message_id: str, attachment: Attachment) -> bytes:
    """The attachment's bytes: inline in the part, or from messages.attachments.get."""
    if attachment.inline_data:
        return decode_base64url(attachment.inline_data)
    gmail_id = checked_id(attachment.gmail_id, ATTACHMENT_KIND)
    fetched = client.get(f"messages/{message_id}/attachments/{gmail_id}")
    return decode_base64url(str(fetched.get("data", "")))
