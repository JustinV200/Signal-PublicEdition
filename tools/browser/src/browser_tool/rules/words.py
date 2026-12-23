"""Plain words for rule changes, shared by the owner dialog and the Browser page."""

from collections.abc import Sequence

from browser_tool.rules.diff import KIND_ADD, Change

DIALOG_TITLE = "Signal browser: change site access and ask rules"
MAX_DIALOG_CHARS = 2000
PROFILE_WORDS = {
    "desktop": "desktop browser",
    "jobs": "job runner's browser",
    "docker": "container browser",
}
_CATEGORY_WORDS = {"purchase": "purchases", "send": "sends", "delete": "deletes"}
# field -> (words when an entry is added, words when removed)
_LIST_WORDS = {
    "allow": ("Allow site: {}", "Stop allowing site: {}"),
    "deny": ("Block site: {}", "Unblock site: {}"),
    "always_confirm": ("Ask before: {}", "Stop asking before: {}"),
    "patterns": ("Add ask pattern: {}", "Remove ask pattern: {}"),
    "no_confirm_origins": (
        "Enter sends without asking on: {}",
        "Ask again before Enter sends on: {}",
    ),
}


def change_words(change: Change) -> str:
    """One change in the owner's words (the table in the plan, section 2)."""
    if change.field == "allow_all":
        if change.value:
            return "Site access: all sites except ones you block (every visit is logged)"
        return "Site access: only sites you allow"
    if change.field == "confirm_timeout_s":
        return f"Unanswered dialogs count as Deny after {change.value} s (was {change.previous} s)"
    added, removed = _LIST_WORDS[change.field]
    value = (
        _CATEGORY_WORDS.get(str(change.value), change.value)
        if change.field == "always_confirm"
        else change.value
    )
    return (added if change.kind == KIND_ADD else removed).format(value)


def _lines(changes: Sequence[Change]) -> str:
    return "\n".join(f"  {change_words(change)}" for change in changes)


def dialog_text(profile: str, file_name: str, changes: Sequence[Change]) -> str:
    """The Allow/Deny dialog message: looser changes first, then the stricter ones.

    Args:
        profile: desktop, jobs or docker.
        file_name: The config file under tools/browser the save writes.
        changes: Every change in the save, looser and stricter.

    Returns:
        The message; the caller refuses (too_long) past MAX_DIALOG_CHARS.
    """
    looser = [change for change in changes if change.is_looser]
    stricter = [change for change in changes if not change.is_looser]
    parts = [
        f"Let the {PROFILE_WORDS[profile]} do more?\n"
        f"Saving writes every change below to tools/browser/{file_name}."
    ]
    if looser:
        parts.append(f"Lets it do more:\n{_lines(looser)}")
    if stricter:
        parts.append(f"Also (stricter):\n{_lines(stricter)}")
    parts.append("Allow saves all of these. Deny saves none.")
    return "\n\n".join(parts)
