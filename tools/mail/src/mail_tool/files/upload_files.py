"""read_attachments: check and read every file one draft attaches, under one total size cap.

Each file goes through read_checked_file, which is given only what is left of
the [uploads] max_mb cap, so the files together can never pass it.
"""

from collections.abc import Sequence

from mail_tool.config import UploadSettings, resolve_tool_path
from mail_tool.files.checked_read import CheckedFile, read_checked_file

BYTES_PER_MB = 1024 * 1024


def read_attachments(paths: Sequence[str], settings: UploadSettings) -> list[CheckedFile]:
    """Read each path once, in order.

    Args:
        paths: Full absolute paths the model gave (drive paths on Windows).
        settings: The [uploads] roots (relative to tools/mail or absolute) and max_mb.

    Returns:
        The files' names, bytes and MIME types.

    Raises:
        FileRefused: The first file that breaks a rule, or the files together pass max_mb.
    """
    roots = [resolve_tool_path(root) for root in settings.roots]
    remaining = int(settings.max_mb * BYTES_PER_MB)
    files = []
    for path in paths:
        checked = read_checked_file(path, roots, remaining)
        remaining -= len(checked.data)
        files.append(checked)
    return files
