"""The daemon's words -> the console's status, code and words (API contract part 8).

The admin refusals the daemon is rewording aren't pinned here.
"""

import pytest

from signal_console.rooms import error_for
from signal_console.rooms.errors import with_code


@pytest.mark.parametrize(
    ("path", "said", "status", "code", "words"),
    [
        ("/x", "no route /x", 501, "not_built", "Not available yet"),
        ("/chat/list", "no room abc", 404, "no_room", "isn't on this PC"),
        ("/join/confirm", "The invite no longer works; ask for a new one. (x)", 409,
         "no_invite", "That invite no longer works"),
        ("/join/confirm", "Pair again with the code.", 409, "refused", "nothing was sent"),
        ("/join/pair", "The code was refused: busy, try again", 409, "refused", "is busy"),
        ("/join/pair", "The code was refused: wrong code", 409, "code_wrong", "didn't work"),
        ("/join/pair", "Couldn't reach the person who made the code. Are they online?", 409,
         "unreachable", "whoever made the code"),
        ("/join/invites/accept", "Couldn't reach them: timed out", 409, "unreachable",
         "whoever invited you"),
        ("/join/pair", "You're already in this room.", 409, "already_member",
         "You're already in this room."),
        ("/x", "item: bad recovery signature", 409, "bad_recovery_code", "isn't right"),
        ("/skills/approve", "The skill changed since you reviewed it. Review it again.", 409,
         "skill_changed", "Review it again."),
        ("/files/list", "you aren't a member of that room", 409, "refused",
         "File sync stopped."),
        ("/code/repos/rules", "a folder can't start with '!' or '/' ('/src/web')", 409, "refused",
         "can't start with"),
        ("/code/repos/rules", "not a branch name or pattern: '/a/b'", 409, "refused",
         "isn't a branch name"),
        ("/code/repos/link", "this remote is already linked from C:\\code\\a", 409, "refused",
         "already linked"),
        ("/code/repos/link", "no remote 'x' in C:\\code\\a (error: No such remote 'x')", 409,
         "refused", "no remote with that name"),
        ("/code/repos/link",
         "no remote 'origin' in C:\\code\\a (fatal: not a git repository (or any parent))", 409,
         "refused", "Check that it's a git repository"),
        ("/join/status", "You haven't started joining this room.", 404, "no_room", "room"),
        ("/member_relay/set", "you aren't a member of that room", 409, "refused",
         "you aren't a member"),
        ("/chat/list", "This room isn't ready yet. Try again in a moment.", 409, "not_ready",
         "isn't ready yet"),
        ("/chat/send", "Too many earlier requests like this one are still running, so this one "
         "wasn't started. Try again in a moment.", 409, "busy", "wasn't started"),
        ("/files/deletes/send", "Signal couldn't save that. Try again.", 409, "refused",
         "couldn't save that"),
        ("/files/deletes/send", "The list changed; look again.", 409, "changed_meanwhile",
         "changed since you checked"),
        ("/join/vote", "We're checking whether they've voted. Try again in a moment.", 409,
         "refused", "checking whether"),
        ("/skills/import", "This room already has a 'x' skill.", 409, "skill_taken",
         "already has a skill"),
    ],
)  # fmt: skip
def test_known_words(path, said, status, code, words):
    error = error_for(path, 400, said)
    assert (error.status, error.code) == (status, code)
    assert words in error.words
    assert error.daemon_words == said
    assert "C:\\" not in error.words and "/src" not in error.words


@pytest.mark.parametrize("daemon_code", [None, "bad_request", "unreachable", "refused"])
@pytest.mark.parametrize(
    "said",
    [
        "You left the room, but some files couldn't be deleted: C:\\Users\\me\\secret",
        "couldn't launch that file: [WinError 2] C:\\Users\\me\\secret",
        "can't read settings.json: [Errno 13] Permission denied: 'C:\\Users\\me\\secret'",
        "[WinError 32] The file is in use: 'C:\\Users\\me\\secret'",
    ],
)
def test_a_local_path_never_reaches_the_words(said, daemon_code):
    error = with_code(error_for("/files/open", 400, said), daemon_code)
    assert "secret" not in str(error.body())


def test_a_refused_code_keeps_the_more_specific_row():
    error = with_code(error_for("/x", 400, "No such room."), "refused")
    assert (error.status, error.code) == (404, "no_room")


def test_unlisted_text_is_cleaned_and_cut():
    error = error_for("/x", 400, "bad\nname \u202eevil " + "a" * 5000)
    assert error.code == "refused"
    assert len(error.words) <= 300 and error.words.isprintable()
    assert error_for("/x", 400, "\u202e\n").words == "The rooms daemon refused that."


@pytest.mark.parametrize(
    "said",
    [
        "Can't read C:\\Users\\me\\secret\\relays.json: Expecting value",
        "C:\\Users\\me\\secret\\profile.json isn't a version 1 profile.",
        "No profile yet (\\\\host\\share\\secret is missing)",
        "can't store /home/me/secret/cert.json",
        "CAN'T READ secret",
        "see file:///home/secret",
    ],
)
def test_unlisted_text_about_a_local_file_is_replaced(said):
    assert "secret" not in str(error_for("/join/confirm", 400, said).body())


@pytest.mark.parametrize(
    "said", ["Type /clear first.", "Use and/or.", "Couldn't reach https://relay.test/a/b"]
)
def test_urls_and_slash_words_are_not_paths(said):
    assert error_for("/x", 400, said).words == said


def test_a_refused_repo_link_gets_its_own_words():
    error = error_for("/code/repos/link", 400, "C:\\secret isn't a git repository")
    assert error.words.startswith("Couldn't link that folder")
