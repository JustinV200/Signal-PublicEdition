"""chunk_reply: an owner-channel reply cut into marked, numbered texts (DESIGN.md 9.2 step 3).

Every text starts with AGENT_MARKER, the router's backstop against reading the
agent's own posts as commands. A reply that fits is one text. A longer one is
cut at whitespace into at most MAX_CHUNKS texts numbered "(1/3)"; anything past
that is dropped, and the last text ends with MORE_ON_PC.
"""

AGENT_MARKER = "[agent]"
MAX_CHUNK_CHARS = 1000
MAX_CHUNKS = 3
MORE_ON_PC = " ...more on the PC"
# Room for "[agent] (3/3) " in front of each numbered chunk.
_NUMBERED_PREFIX_CHARS = len(f"{AGENT_MARKER} ({MAX_CHUNKS}/{MAX_CHUNKS}) ")


def chunk_reply(text: str) -> list[str]:
    """The texts to post for `text` (already cleaned and plain).

    Args:
        text: The reply, non-empty.

    Returns:
        1 to MAX_CHUNKS texts, each at most MAX_CHUNK_CHARS and starting with AGENT_MARKER.
    """
    single = f"{AGENT_MARKER} {text}"
    if len(single) <= MAX_CHUNK_CHARS:
        return [single]
    budget = MAX_CHUNK_CHARS - _NUMBERED_PREFIX_CHARS
    pieces: list[str] = []
    rest = text
    while rest and len(pieces) < MAX_CHUNKS:
        is_last_allowed = len(pieces) == MAX_CHUNKS - 1
        if is_last_allowed and len(rest) > budget:
            pieces.append(_cut(rest, budget - len(MORE_ON_PC)) + MORE_ON_PC)
            break
        piece = _cut(rest, budget)
        pieces.append(piece)
        rest = rest[len(piece) :].lstrip()
    total = len(pieces)
    return [f"{AGENT_MARKER} ({n}/{total}) {piece}" for n, piece in enumerate(pieces, start=1)]


def _cut(text: str, limit: int) -> str:
    """The start of `text`, at most `limit` chars, ending at whitespace when one is near."""
    if len(text) <= limit:
        return text
    space = text.rfind(" ", limit // 2, limit + 1)
    newline = text.rfind("\n", limit // 2, limit + 1)
    end = max(space, newline)
    return text[:end].rstrip() if end > 0 else text[:limit]
