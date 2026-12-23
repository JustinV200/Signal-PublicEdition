"""The text rules for chat and agent messages, for sending and for reading peers' fields.

Part of chat/. Peer text is untrusted: control and invisible formatting characters (NUL, bidi
overrides, lone surrogates) are refused so they can't hide or reorder what a reader sees.
"""

import unicodedata

MAX_CHAT_BYTES = 16384
MAX_AGENT_TEXT_BYTES = 49152
# Zl/Zp (U+2028/2029) are line breaks to some readers, so they could escape chat.md quoting.
# Newline, tab and the two joiners are the only allowed C* characters: U+200D glues emoji, U+200C
# separates letters in Persian and other scripts.
JOINERS = "\u200c\u200d"
_ALLOWED_CONTROL = frozenset("\n\t" + JOINERS)
_BLOCKED = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})
# One reply item's text: even all quotes or newlines (two bytes each in JSON) stays under the
# 64 KiB record cap.
MAX_PART_BYTES = 24_000
MAX_PARTS = 4
CUT_NOTE = "\n[The reply was cut: it was too long.]"
NO_ANSWER = "(The agent gave no answer.)"


class ChatError(ValueError):
    """A message that can't be sent or read, or a bad cursor, room or thread. Shown to the user."""


def _is_blocked(char: str) -> bool:
    """Whether a message may not contain `char`."""
    return unicodedata.category(char) in _BLOCKED and char not in _ALLOWED_CONTROL


def drop_joiners(text: str) -> str:
    """`text` without the joiners, which show as nothing on their own."""
    return "".join(c for c in text if c not in JOINERS)


def _is_blank(text: str) -> bool:
    """Whether a reader would see nothing: only spaces and joiners."""
    return not drop_joiners(text).strip()


def text_problem(text: object, max_bytes: int) -> str | None:
    """Why `text` isn't an acceptable message, in words, or None when it is."""
    if not isinstance(text, str):
        return "must be text"
    # Checked before encoding so a lone surrogate never reaches .encode.
    if any(_is_blocked(c) for c in text):
        return "has a control or invisible formatting character"
    if _is_blank(text):
        return "can't be empty"
    if len(text.encode("utf-8")) > max_bytes:
        return f"is over {max_bytes} bytes"
    return None


def clean_outgoing(text: object) -> str:
    """The text to send: newlines normalised to \n and outer whitespace stripped.

    Raises:
        ChatError: Not text, or it breaks the text rules.
    """
    if not isinstance(text, str):
        raise ChatError("a message must be text")
    cleaned = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    problem = text_problem(cleaned, MAX_CHAT_BYTES)
    if problem:
        raise ChatError(f"a message {problem}")
    return cleaned


def _split(text: str, limit: int) -> tuple[str, str]:
    """(a head of at most `limit` UTF-8 bytes, the rest), cut at a late newline if there is one.

    Only that newline is dropped, so the rest keeps its indentation.
    """
    data = text.encode("utf-8")
    if len(data) <= limit:
        return text, ""
    head = data[:limit].decode("utf-8", "ignore")  # drops a code point cut in half
    newline = head.rfind("\n", len(head) * 3 // 4)
    if newline > 0:
        return head[:newline], text[newline + 1 :]
    return head, text[len(head) :]


def agent_parts(text: str) -> list[str]:
    """Agent output as postable reply texts: at most MAX_PARTS of MAX_PART_BYTES each.

    Blocked characters are dropped; output too long for the parts ends with CUT_NOTE.
    """
    rest = "".join(c for c in text if not _is_blocked(c)).strip()
    if _is_blank(rest):
        return [NO_ANSWER]
    parts: list[str] = []
    while rest and len(parts) < MAX_PARTS:
        head, rest = _split(rest, MAX_PART_BYTES)
        if not _is_blank(head):  # a long run of blank space is no reply on its own
            parts.append(head)
    if rest:
        room_for_note = MAX_PART_BYTES - len(CUT_NOTE.encode("utf-8"))
        parts[-1] = _split(parts[-1], room_for_note)[0] + CUT_NOTE
    return parts
