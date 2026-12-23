"""The voice fast-path table (plan D7): which spoken requests skip main.

`match(request)` maps a request (wake phrase already stripped) to a
FastCommand, or None when it goes to main. Matching ignores case,
punctuation and a leading or trailing "please", because Whisper writes
"Pause the music." for the same words. Only whole phrases match: "pause the
music after this song" goes to main. "Claude, stop" isn't here: the voice
loop's stop phrases (loop/phrases/stop.py) already interrupt main.
"""

import re
from dataclasses import dataclass

# Actions. NEW acts on main (the voice loop's relay); the rest run tool CLIs.
PAUSE, PLAY, NEXT, PREV, VOLUME = "pause", "play", "next", "prev", "volume"
PLAY_SEARCH, QUEUE, NOW_PLAYING = "play_search", "queue", "now_playing"
SLEEP, WAKE, BRIEF, NEW = "sleep", "wake", "brief", "new"

# Whole phrases (after normalize) and the action each runs.
PHRASES: dict[str, str] = {
    **dict.fromkeys(
        ("pause", "pause the music", "pause music", "stop the music", "stop music"), PAUSE
    ),
    **dict.fromkeys(
        ("play", "resume", "unpause", "play music", "play the music", "resume the music"), PLAY
    ),
    **dict.fromkeys(
        ("next", "skip", "next song", "next track", "skip this", "skip this song", "skip song"),
        NEXT,
    ),
    **dict.fromkeys(("previous", "previous song", "previous track", "last song"), PREV),
    **dict.fromkeys(
        ("whats playing", "what is playing", "what song is this", "whats this song"), NOW_PLAYING
    ),
    **dict.fromkeys(("good night", "goodnight"), SLEEP),
    "good morning": WAKE,
    **dict.fromkeys(("brief", "brief me", "catch me up"), BRIEF),
    **dict.fromkeys(("new", "new conversation", "start over", "start fresh"), NEW),
}
# Requests that look like "play <query>" but go to main: the CLI has no
# liked-songs command (main can use music_play_liked).
MAIN_PHRASES = frozenset({"play my liked songs", "play liked songs", "play my likes"})
# "<word> <query>" commands; the query keeps the user's own words and casing.
QUERY_WORDS: dict[str, str] = {"play": PLAY_SEARCH, "queue": QUEUE}
_VOLUME = re.compile(r"(?:(?:set|turn) )?(?:the )?volume (?:to )?(?P<percent>\d{1,3})(?: percent)?")
MAX_VOLUME = 100
COURTESY_WORD = "please"
# Apostrophes vanish ("what's" -> "whats"); every other non-word character is a space.
_APOSTROPHES = re.compile(r"['’‘]")
_NON_WORD = re.compile(r"[\W_]+")
_OUTER_PUNCTUATION = " \t\n.,!?;:\"'“”‘’-"


@dataclass(frozen=True)
class FastCommand:
    """One matched command.

    Attributes:
        action: One of the action names above.
        argument: The query or volume for an argument command, else "".
    """

    action: str
    argument: str = ""


def normalize(text: str) -> str:
    """Lower-cased words with no punctuation or apostrophes, single-spaced."""
    words = _NON_WORD.sub(" ", _APOSTROPHES.sub("", text.casefold())).split()
    if words and words[0] == COURTESY_WORD:
        words = words[1:]
    if words and words[-1] == COURTESY_WORD:
        words = words[:-1]
    return " ".join(words)


def match(request: str) -> FastCommand | None:
    """The fast command `request` is, or None when it goes to main."""
    phrase = normalize(request)
    if phrase in PHRASES:
        return FastCommand(PHRASES[phrase])
    volume = _VOLUME.fullmatch(phrase)
    if volume is not None:
        percent = int(volume["percent"])
        return FastCommand(VOLUME, str(percent)) if percent <= MAX_VOLUME else None
    word, _, rest = phrase.partition(" ")
    if phrase in MAIN_PHRASES or word not in QUERY_WORDS or not rest:
        return None
    return FastCommand(QUERY_WORDS[word], _query(request))


def _query(request: str) -> str:
    """The request minus its command word, in the user's own words.

    Words that normalize to nothing (a "please", stray punctuation) are trimmed
    from both ends first, then the outer punctuation of what's left.
    """
    words = request.split()
    while words and not normalize(words[0]):
        words.pop(0)
    while words and not normalize(words[-1]):
        words.pop()
    return " ".join(words[1:]).strip(_OUTER_PUNCTUATION)
