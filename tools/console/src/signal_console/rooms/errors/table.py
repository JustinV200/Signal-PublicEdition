"""The daemon's refusals as the console's errors (API contract part 8).

The daemon sends words (and, in newer builds, a contract `code` beside them). The words
pick the row; a known code the row disagrees with wins, except `refused`. An unlisted
refusal shows the daemon's own words, cleaned. Stateless.
"""

from dataclasses import dataclass
from typing import Literal

from signal_confirm import sanitize_text

from signal_console.rooms.errors.model import (
    NO_ROOM_WORDS,
    NOT_BUILT_WORDS,
    RoomsError,
    daemon_error,
)
from signal_console.rooms.local_paths import holds_local_path

MAX_DAEMON_WORDS = 300
REFUSED_WORDS = "The rooms daemon refused that."
HIDDEN_WORDS = "The rooms daemon couldn't read or write a file on this PC."
# This route echoes the path the person typed, so its refusal gets words that fit.
LINK_PATH = "/code/repos/link"
LINK_WORDS = "Couldn't link that folder. Check that it's a git repository on this PC."

_CODE_WRONG = "That code didn't work. Check it and try again."
_NO_INVITE = "That invite no longer works. Ask for a new one."
_NO_SERVICE = "The connection service isn't running on this PC."
_BAD_RECOVERY = "That recovery code isn't right. It is 24 letters and digits."
_NEEDS_RECOVERY = "You need the recovery code to do this. Without it you can still end the room."
_CONFLICT = "Someone else changed this at the same time. Look again and retry."
_CHANGED = "The room changed since you checked. Check again."
_SKILL_TAKEN = "This room already has a skill with this name."
_UNREACHABLE = "Couldn't reach {who}. They may be offline; try again when they're online."
# A second yes or refusal on a file that did go out gets this too, so it can't say "not shared".
GONE_SHARE_WORDS = (
    "That file isn't waiting any more. It was shared, refused or ran out. Check the room's files."
)


@dataclass(frozen=True)
class Rule:
    """One row: how the daemon's words are matched and what the console says instead.

    Attributes:
        match: The daemon's text (or part of it).
        how: Whether `match` is the whole text, its start, or anywhere in it.
        status: The console's status.
        code: The contract's error code.
        words: The console's words; None keeps the daemon's, cleaned.
        paths: Daemon path prefixes the rule is limited to; empty means every path.
    """

    match: str
    how: Literal["exact", "prefix", "contains"]
    status: int
    code: str
    words: str | None
    paths: tuple[str, ...] = ()

    def fits(self, path: str, daemon_words: str) -> bool:
        """Whether this row is about `daemon_words` from a call to `path`."""
        if self.paths and not path.startswith(self.paths):
            return False
        if self.how == "exact":
            return daemon_words == self.match
        if self.how == "prefix":
            return daemon_words.startswith(self.match)
        return self.match in daemon_words


def _exact(match: str, code: str, words: str | None = None, status: int = 409) -> Rule:
    return Rule(match, "exact", status, code, words)


def _prefix(match: str, code: str, words: str | None = None, status: int = 409) -> Rule:
    return Rule(match, "prefix", status, code, words)


# First match wins.
RULES: tuple[Rule, ...] = (
    _prefix("no route ", "not_built", NOT_BUILT_WORDS, 501),
    _exact("No such room.", "no_room", NO_ROOM_WORDS, 404),
    _exact("no such room", "no_room", NO_ROOM_WORDS, 404),
    _prefix("no room ", "no_room", NO_ROOM_WORDS, 404),
    _exact("You haven't started joining this room.", "no_room", NO_ROOM_WORDS, 404),
    _exact("No such invite.", "no_invite", _NO_INVITE),
    _prefix("The code no longer works; ", "no_invite", _NO_INVITE),
    _prefix("The invite no longer works; ", "no_invite", _NO_INVITE),
    _exact("That isn't a code (it looks like ABCDE-FGHJKM).", "code_wrong", _CODE_WRONG),
    _exact("That code's secret part is wrong.", "code_wrong", _CODE_WRONG),
    _exact("Pair again with the code.", "refused",
           "This took too long, so nothing was sent. If you had a code, enter it again or ask "
           "for a new one. If you were invited, click Review on the invite again."),
    _exact("The code was refused: busy, try again", "refused",
           "The other PC is busy. Try again in a moment."),
    _exact("The code was refused: that code isn't open", "code_wrong", _CODE_WRONG),
    _exact("The code was refused: that code has expired", "code_wrong", _CODE_WRONG),
    _exact("The code was refused: wrong code", "code_wrong", _CODE_WRONG),
    _prefix("Couldn't reach the person who made the code.", "unreachable",
            _UNREACHABLE.format(who="whoever made the code")),
    _prefix("Couldn't reach them: ", "unreachable",
            _UNREACHABLE.format(who="whoever invited you")),
    _exact("Can't find the device they used; ask them to join again with a code.", "refused"),
    _exact("The connection service isn't running.", "unreachable", _NO_SERVICE),
    _exact("You're already in this room.", "already_member"),
    _exact("You already asked to join this room.", "already_member"),
    _exact("You're already a member of this room.", "already_member"),
    _exact("You're already in this room on another device.", "already_member"),
    _exact("The room changed since you looked; review it again.", "changed_meanwhile", _CHANGED),
    _exact("The list changed; look again.", "changed_meanwhile", _CHANGED),
    # Amendment 36: an access change decided on an old `rev`.
    _exact("Your choices for this room changed. Look again.", "changed_meanwhile", _CHANGED),
    _exact("We're checking whether they've voted. Try again in a moment.", "refused"),
    Rule("This room already has a '", "prefix", 409, "skill_taken", _SKILL_TAKEN,
         ("/skills/import",)),
    _prefix("Someone else changed the same thing at the same time;", "conflict", _CONFLICT),
    _prefix("Without your recovery code", "needs_recovery_code", _NEEDS_RECOVERY),
    _prefix("That isn't a recovery code.", "bad_recovery_code", _BAD_RECOVERY),
    # The daemon's plain wording of the "not signed by the current recovery key" reason.
    _exact("That isn't this room's current recovery code.", "bad_recovery_code", _BAD_RECOVERY),
    Rule("not signed by the current recovery key", "contains", 409, "bad_recovery_code",
         _BAD_RECOVERY),
    Rule("bad recovery signature", "contains", 409, "bad_recovery_code", _BAD_RECOVERY),
    Rule("this recovery code was used more than once", "contains", 409, "bad_recovery_code",
         _BAD_RECOVERY),
    _exact("The skill changed since you reviewed it. Review it again.", "skill_changed"),
    _exact("The folder changed since you reviewed it. Review it again.", "skill_changed"),
    _prefix("Skills need this room at Full trust", "refused",
            "Opt in to Full trust to use room skills"),
    _exact("you can't post in this room now", "refused"),
    _exact("Nobody who can run this is online.", "refused"),
    _exact("This member's machine is busy with other asks for now.", "refused"),
    _exact("executables can't be opened here, use Show in folder", "refused",
           "script: opens only in its folder"),
    _prefix("that file isn't fully synced yet", "refused", "not synced yet"),
    Rule("you aren't a member of that room", "exact", 409, "refused",
         "File sync stopped. Your copy stays here.", ("/files/",)),
    # These two daemon messages hold a local path, so their words are always replaced.
    _prefix("You left the room, but some files couldn't be deleted: ", "refused",
            "You left. Some files couldn't be deleted."),
    _prefix("couldn't launch that file: ", "refused", "Couldn't open that file."),
    # These quote a rule or a path, so each gets its own true words.
    Rule("can't start with '!' or '/'", "contains", 409, "refused",
         "A rule can't start with '!' or '/'.", ("/code/repos/",)),
    Rule("not a branch name or pattern", "contains", 409, "refused",
         "That isn't a branch name or pattern.", ("/code/repos/",)),
    # The daemon says the same when it is this very folder, so the words don't say which.
    Rule("this remote is already linked from", "contains", 409, "refused",
         "This remote is already linked in this room.", ("/code/repos/",)),
    # git's own words for it. The daemon starts every other git failure "no remote '" too.
    Rule("No such remote '", "contains", 409, "refused",
         "That folder has no remote with that name.", ("/code/repos/",)),
    Rule("no remote '", "contains", 409, "refused", LINK_WORDS, ("/code/repos/",)),
    _exact("File sharing is off for this room.", "refused"),
    _exact("Sharing files needs Full trust.", "refused"),
    _exact("Another share is still running. Try again.", "refused"),
    _exact("No such waiting share.", "refused", GONE_SHARE_WORDS),
    _exact("That isn't the file you looked at. Look again.", "changed_meanwhile"),
    _exact("your membership or mode changed while linking; try again", "busy",
           "Your membership or mode changed while linking. Try again."),
    # Contract Amendment 26. With `busy` nothing was started, so a send or vote never went out.
    _exact("This room isn't ready yet. Try again in a moment.", "not_ready"),
    _exact("Too many earlier requests like this one are still running, so this one wasn't "
           "started. Try again in a moment.", "busy"),
    # Amendment 50: a save that failed on disk, from /files/deletes/send and the skill routes.
    _exact("Signal couldn't save that. Try again.", "refused"),
    # /dm/open: the page offers Unblock beside it.
    _exact("You blocked this person. Unblock them first.", "you_blocked"),
)  # fmt: skip

# The status of each code a daemon may send, and the words for one no row agrees with
# (None: the daemon's words). The `daemon_*` codes are the console's own, never taken.
CODES: dict[str, tuple[int, str | None]] = {
    "bad_request": (400, None),
    "no_room": (404, NO_ROOM_WORDS),
    "no_invite": (409, _NO_INVITE),
    "refused": (409, None),
    "changed_meanwhile": (409, _CHANGED),
    "conflict": (409, _CONFLICT),
    "skill_changed": (409, None),
    "skill_taken": (409, _SKILL_TAKEN),
    "code_wrong": (409, _CODE_WRONG),
    "code_closed": (409, "This code is closed after 3 wrong tries. Ask for a new one."),
    "unreachable": (409, None),
    "already_member": (409, None),
    "needs_recovery_code": (409, _NEEDS_RECOVERY),
    "bad_recovery_code": (409, _BAD_RECOVERY),
    "not_ready": (409, None),
    "busy": (409, None),
    "not_built": (501, NOT_BUILT_WORDS),
}


def error_for(path: str, status: int, daemon_words: str) -> RoomsError:
    """The console's error for a daemon reply that wasn't a success.

    Args:
        path: The daemon path that was called.
        status: The daemon's HTTP status; only a 400 is a refusal with words to match.
        daemon_words: The reply's `error` text.
    """
    if status != 400:
        return daemon_error(daemon_words)
    rule = next((rule for rule in RULES if rule.fits(path, daemon_words)), None)
    if rule is None:
        is_link = path == LINK_PATH and _must_hide(daemon_words)
        error = _refusal(409, "refused", LINK_WORDS if is_link else None, daemon_words)
        error.is_unlisted = not is_link
        return error
    return _refusal(rule.status, rule.code, rule.words, daemon_words)


def with_code(error: RoomsError, daemon_code: object) -> RoomsError:
    """`error`, or the one for the code the daemon sent when it is known and says otherwise.

    `refused` says nothing a matched row doesn't, so it changes nothing. A code with no words
    of its own keeps `error.words`, so words a row replaced (a local path) never come back.
    """
    if not isinstance(daemon_code, str) or daemon_code not in CODES:
        return error
    if daemon_code in (error.code, "refused"):
        return error
    status, words = CODES[daemon_code]
    coded = _refusal(status, daemon_code, words or error.words, error.daemon_words or "")
    coded.is_unlisted = error.is_unlisted and words is None  # still the same words
    return coded


def _must_hide(daemon_words: str) -> bool:
    """Whether the text is about a file here, whose path the page mustn't see."""
    return daemon_words.lower().startswith("can't read ") or holds_local_path(daemon_words)


def _refusal(status: int, code: str, words: str | None, daemon_words: str) -> RoomsError:
    if words is None and _must_hide(daemon_words):
        words = HIDDEN_WORDS
    if words is None:
        words = sanitize_text(daemon_words, MAX_DAEMON_WORDS) or REFUSED_WORDS
    return RoomsError(status, code, words, daemon_words=daemon_words)
