"""match_names: which saved contacts a name typed into rcs_send_new means (DESIGN.md 8).

An exact full name wins. Otherwise each word of the query must start the
matching word of the saved name, in order, from any word on: "Dan" means
"Dan Lee" and "Daniel Ortiz" but not "Jordan Smith", and "sam riv" means
"Sam Rivera". Both sides are casefolded and accent-folded ("Zoe" finds "Zoë").
Bare substrings never match, so a short query can't land on the wrong person.
"""

import unicodedata
from collections.abc import Sequence

from rcs_tool.engine import Participant

# Shorter names match too many contacts to be a deliberate pick.
MIN_NAME_QUERY_CHARS = 3


def match_names(
    people: Sequence[Participant], query: str, saved_contacts: dict[str, str]
) -> list[Participant]:
    """The saved contacts `query` names: exact full-name matches, else word-prefix matches.

    Args:
        people: Saved contacts to choose from.
        query: The typed name (at least MIN_NAME_QUERY_CHARS, checked by the caller).
        saved_contacts: Participant id to saved name.
    """
    wanted = fold(query).split()
    if not wanted:
        return []
    exact = [p for p in people if fold(saved_contacts[p.id]).split() == wanted]
    return exact or [p for p in people if _starts_words(fold(saved_contacts[p.id]).split(), wanted)]


def fold(text: str) -> str:
    """Casefolded, with accents dropped (NFKD, then no combining marks)."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in decomposed if not unicodedata.combining(c))


def _starts_words(name_words: list[str], query_words: list[str]) -> bool:
    """True when the query words prefix consecutive name words, starting at any word."""
    last_start = len(name_words) - len(query_words)
    return any(
        all(name_words[start + i].startswith(word) for i, word in enumerate(query_words))
        for start in range(last_start + 1)
    )
