"""The rules that are only for the backup: what it leaves out because it can be made again, and
the words `status` and `sources` show for it.
"""

from signal_backup.parts.lean.chats import chat_patterns
from signal_backup.parts.lean.report import REASONS, left_out_lines
from signal_backup.parts.lean.rules import lean_patterns

__all__ = ["REASONS", "chat_patterns", "lean_patterns", "left_out_lines"]
