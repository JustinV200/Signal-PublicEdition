"""`browser-rules show`: one profile's rules in force, what's held back, and its check.

Read-only: it never writes the config file or the approved-rules record.
"""

from typing import Any

from browser_tool.rules import (
    DEFAULT_FILES,
    RulesFiles,
    change_words,
    diff_rules,
    read_state,
    rules_hash,
    rules_to_json,
)
from browser_tool.server.check import EXIT_OK, check_summary

FILE_PREFIX = "tools/browser/"


def show_json(profile: str, files: RulesFiles = DEFAULT_FILES) -> dict[str, Any]:
    """The `show` JSON object for `profile`.

    Args:
        profile: desktop, jobs or docker.
        files: Where the config files and records live.

    Returns:
        The object of the plan's section 2: rules in force, the file's rules, their
        hash, the held-back changes ("pending"), approval state and the config check.
        A file that can't be edited has null rules and the reason in `problem`.
    """
    state = read_state(profile, files)
    code, summary = check_summary(files.config_path(profile), files)
    check = {"ok": code == EXIT_OK, "words": summary["words"], "fix": summary["fix"]}
    pending = []
    if state.rules is not None and state.rules != state.file_rules:
        pending = [
            {"words": change_words(change), "looser": change.is_looser}
            for change in diff_rules(state.rules, state.file_rules)
        ]
    return {
        "ok": True,
        "profile": profile,
        "file": FILE_PREFIX + state.path.name,
        "exists": state.exists,
        "editable": state.editable,
        "problem": state.problem,
        "rules": rules_to_json(state.rules) if state.rules else None,
        "file_rules": rules_to_json(state.file_rules) if state.file_rules else None,
        "base_hash": rules_hash(state.rules) if state.rules else None,
        "pending": pending,
        "approval": state.approval,
        "approved_at": state.approved_at,
        "allow_secret_fields": bool(state.settings and state.settings.gates.allow_secret_fields),
        "check": check,
    }
