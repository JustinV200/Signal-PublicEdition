"""Public API of rcs_tool.archive: read gmcli's SQLite archive in insertion order (read-only)."""

from rcs_tool.archive.reader import (
    SUPPORTED_SCHEMA_VERSION,
    ArchiveError,
    ArchiveReader,
    ArchiveRow,
    SendTarget,
)

__all__ = ["SUPPORTED_SCHEMA_VERSION", "ArchiveError", "ArchiveReader", "ArchiveRow", "SendTarget"]
