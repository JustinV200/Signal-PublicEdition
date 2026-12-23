"""Public API of browser_tool.rules.writer: save a rule proposal to a config file.

`apply_rules` is the only way rules reach disk: it asks the owner when a change lets the
browser do more, then rewrites just the seven rule keys and the approved-rules record.
"""

from browser_tool.rules.writer.apply import ApplyRequest, ApplyResult, AskOwner, apply_rules
from browser_tool.rules.writer.errors import RulesWriteError
from browser_tool.rules.writer.toml_edit import replace_rules

__all__ = [
    "ApplyRequest",
    "ApplyResult",
    "AskOwner",
    "RulesWriteError",
    "apply_rules",
    "replace_rules",
]
