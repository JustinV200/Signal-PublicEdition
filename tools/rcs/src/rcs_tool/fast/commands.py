"""The fast-path command table (DESIGN.md 9.2 step 1): which owner texts skip main.

`FastTable(aliases).match(text)` maps an exact command to a FastCommand, or None
(the text goes to main). Matching case-folds and ignores surrounding
whitespace and punctuation. Aliases (`owner.fast_aliases`) may only name a
built-in no-argument phrase, so rcs.toml can't add a new command.
"""

import re
import string
from collections.abc import Mapping
from dataclasses import dataclass

from rcs_tool.config import ConfigError

# Actions. STOP and NEW act on main (the dispatcher's controls).
PAUSE, PLAY, TOGGLE, NEXT, PREV = "pause", "play", "toggle", "next", "prev"
VOLUME, PLAY_SEARCH, QUEUE, NOW_PLAYING = "volume", "play_search", "queue", "now_playing"
SLEEP, WAKE, BRIEF, STATUS, HELP = "sleep", "wake", "brief", "status", "help"
STOP, NEW = "stop", "new"

# Exact phrases (after normalize) and the action each runs.
PHRASES: dict[str, str] = {
    "pause": PAUSE,
    "play": PLAY,
    "toggle": TOGGLE,
    "next": NEXT,
    "skip": NEXT,
    "prev": PREV,
    "back": PREV,
    "what's playing": NOW_PLAYING,
    "song": NOW_PLAYING,
    "good night": SLEEP,
    "good morning": WAKE,
    "brief": BRIEF,
    "status": STATUS,
    "help": HELP,
    "stop": STOP,
    "new": NEW,
}
# Texts that look like "play <query>" but go to main: the CLI has no
# liked-songs command, and audiohub's MCP has music_play_liked.
MAIN_PHRASES = frozenset({"play my liked songs", "play liked songs", "play my likes"})
# "<word> <argument>" commands.
ARGUMENT_WORDS: dict[str, str] = {"volume": VOLUME, "play": PLAY_SEARCH, "queue": QUEUE}
MAX_VOLUME = 100
_TRIM = string.whitespace + string.punctuation
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
# Phones type curly apostrophes ("what’s playing").
_APOSTROPHES = str.maketrans({"’": "'", "‘": "'"})
# What normalize strips from the start: Unicode spaces, punctuation, curly apostrophes.
_LEADING = re.compile(rf"^[\s{re.escape(_TRIM)}’‘]+")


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
    """Case-folded, straight apostrophes, single spaces, no surrounding punctuation."""
    return " ".join(text.translate(_APOSTROPHES).casefold().split()).strip(_TRIM)


class FastTable:
    """The built-in phrases plus checked aliases."""

    def __init__(self, aliases: Mapping[str, str]) -> None:
        """Args: aliases: extra phrase -> built-in phrase, from `owner.fast_aliases`.

        Raises:
            ConfigError: An alias is empty, shadows a built-in, or names anything but a
                built-in phrase.
        """
        self._phrases = dict(PHRASES)
        for alias, target in aliases.items():
            key = normalize(alias)
            if not key or key in PHRASES or key.split()[0] in ARGUMENT_WORDS:
                raise ConfigError(f"owner.fast_aliases: {alias!r} can't be an alias")
            if normalize(target) not in PHRASES:
                raise ConfigError(f"owner.fast_aliases: {target!r} isn't a built-in command")
            self._phrases[key] = PHRASES[normalize(target)]

    def match(self, text: str) -> FastCommand | None:
        """The command `text` is, or None when it's for main."""
        # Control characters become spaces first (a NUL can't be an argv item), so
        # the phrase and the query below come from the same text.
        clean = _CONTROL.sub(" ", text)
        phrase = normalize(clean)
        if phrase in self._phrases:
            return FastCommand(self._phrases[phrase])
        if phrase in MAIN_PHRASES:
            return None
        word, _, rest = phrase.partition(" ")
        action = ARGUMENT_WORDS.get(word)
        if action is None or not rest:
            return None
        if action == VOLUME:
            return FastCommand(VOLUME, rest) if _is_volume(rest) else None
        # The query keeps the owner's own casing and characters; only leading
        # punctuation ("- play jazz", "’’ play jazz") and outer whitespace go,
        # as in normalize. It's always one argv item.
        parts = _LEADING.sub("", clean).split(maxsplit=1)
        return FastCommand(action, parts[1].strip()) if len(parts) == 2 else None


def _is_volume(text: str) -> bool:
    return text.isascii() and text.isdigit() and int(text) <= MAX_VOLUME
