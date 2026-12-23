"""What the desk group's providers share: summary lines and file facts.

Public API: `parse_summary`, `list_files`, `count_lines`, `iso_mtime`, `repo_path`,
`size_words`. Depends on `tool_pages.frame` only. The underscore keeps provider discovery
from reading it as a tool.
"""

from signal_console.server.tool_pages.desk._shared.files import (
    count_lines,
    iso_mtime,
    list_files,
    repo_path,
    size_words,
)
from signal_console.server.tool_pages.desk._shared.summary import parse_summary

__all__ = ["count_lines", "iso_mtime", "list_files", "parse_summary", "repo_path", "size_words"]
