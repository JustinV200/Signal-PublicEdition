"""Public API of browser_tool.rules: the editable site-access and ask rules.

Model and validation, the loosen/tighten diff, plain-words text, the three
profiles, the approved-rules record, and which rules are in force.
"""

from browser_tool.rules.diff import Change, diff_rules, is_loosening
from browser_tool.rules.governed import (
    DEFAULT_FILES,
    Governed,
    RulesState,
    governed_settings,
    in_force,
    read_state,
)
from browser_tool.rules.model import (
    RULE_KEYS,
    STRICT_RULES,
    Rules,
    RulesError,
    rules_from_json,
    rules_from_settings,
    rules_hash,
    rules_to_json,
    with_rules,
)
from browser_tool.rules.profiles import (
    NOT_SET_UP_WORDS,
    PROFILES,
    RulesFiles,
    profile_for_path,
)
from browser_tool.rules.record import (
    HOW_DIALOG,
    HOW_FIRST_START,
    HOW_STRICTER,
    RecordState,
    read_record,
    read_record_time,
    write_record,
)
from browser_tool.rules.words import (
    DIALOG_TITLE,
    MAX_DIALOG_CHARS,
    PROFILE_WORDS,
    change_words,
    dialog_text,
)

__all__ = [
    "DEFAULT_FILES",
    "DIALOG_TITLE",
    "HOW_DIALOG",
    "HOW_FIRST_START",
    "HOW_STRICTER",
    "MAX_DIALOG_CHARS",
    "NOT_SET_UP_WORDS",
    "PROFILES",
    "PROFILE_WORDS",
    "RULE_KEYS",
    "STRICT_RULES",
    "Change",
    "Governed",
    "RecordState",
    "Rules",
    "RulesError",
    "RulesFiles",
    "RulesState",
    "change_words",
    "dialog_text",
    "diff_rules",
    "governed_settings",
    "in_force",
    "is_loosening",
    "profile_for_path",
    "read_record",
    "read_record_time",
    "read_state",
    "rules_from_json",
    "rules_from_settings",
    "rules_hash",
    "rules_to_json",
    "with_rules",
    "write_record",
]
