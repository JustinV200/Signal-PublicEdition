"""Public API of mail_tool.files: local files for attachments, both ways. Pure: no Gmail.

Sending: read_attachments checks and reads the files a draft attaches.
Receiving: safe_file_name, allowed_suffix and save_new_file save one
attachment into the downloads folder.
"""

from mail_tool.files.checked_read import CheckedFile, read_checked_file
from mail_tool.files.download_names import allowed_suffix, safe_file_name, save_new_file
from mail_tool.files.upload_files import BYTES_PER_MB, read_attachments

__all__ = [
    "allowed_suffix",
    "BYTES_PER_MB",
    "CheckedFile",
    "read_attachments",
    "read_checked_file",
    "safe_file_name",
    "save_new_file",
]
