"""The text rules and the chat and agent field shapes."""

import pytest

from signal_rooms.chat import (
    MAX_AGENT_TEXT_BYTES,
    ChatError,
    agent_parts,
    chat_fields,
    parse_agent,
    parse_chat,
    reply_fields,
)
from signal_rooms.signing import MAX_RECORD_BYTES, canonical_bytes

HEX = "ab" * 32


@pytest.mark.parametrize(
    ("text", "sent"),
    [
        ("  hello  ", "hello"),
        ("a\r\nb\rc", "a\nb\nc"),
        ("\U0001f468\u200d\U0001f469", "\U0001f468\u200d\U0001f469"),
        (
            "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
            "\u0645\u06cc\u200c\u062e\u0648\u0627\u0647\u0645",
        ),
        ("€" * 5461, "€" * 5461),
        ("   ", None),
        ("\u200c \u200d", None),
        ("€" * 5462, None),  # 16386 bytes
        ("a\u202eb", None),
        ("a\u2028b", None),
        ("a\x00b", None),
        ("a\ud800b", None),
        (5, None),
    ],
    ids=[
        "plain",
        "newlines",
        "zwj",
        "zwnj",
        "at-limit",
        "blank",
        "joiners-only",
        "over-limit",
        "bidi",
        "line-sep",
        "nul",
        "surrogate",
        "not-text",
    ],
)
def test_outgoing_text_rules(text, sent):
    if sent is None:
        with pytest.raises(ChatError):
            chat_fields(text)
    else:
        assert chat_fields(text) == {"text": sent}


@pytest.mark.parametrize(
    ("parser", "fields", "ok"),
    [
        (parse_chat, {"text": "hi"}, True),
        (parse_chat, {"text": "hi", "x": 1}, False),
        (parse_chat, {"text": 5}, False),
        (parse_chat, {}, False),
        (parse_agent, {"kind": "ask", "text": "why", "runner": HEX}, True),
        (parse_agent, {"kind": "ask", "text": "why"}, False),
        (parse_agent, {"kind": "ask", "text": "why", "runner": HEX[:-1]}, False),
        (parse_agent, {"kind": "ask", "text": "why", "runner": HEX, "x": 1}, False),
        (parse_agent, {"kind": "reply", "text": "ok", "ask": HEX, "asker": HEX}, True),
        (parse_agent, {"kind": "reply", "text": "ok", "asker": HEX}, False),
        (parse_agent, {"kind": "reply", "text": "ok", "ask": HEX, "asker": "ab" * 31 + "a"}, False),
        (parse_agent, {"kind": "tell", "text": "ok"}, False),
        (
            parse_agent,
            {"kind": "reply", "text": "x" * (MAX_AGENT_TEXT_BYTES + 1), "ask": HEX, "asker": HEX},
            False,
        ),
    ],
    ids=[
        "chat",
        "extra-key",
        "non-str",
        "missing",
        "ask",
        "ask-no-runner",
        "ask-short-runner",
        "ask-extra-key",
        "reply",
        "no-ask",
        "short-asker",
        "unknown-kind",
        "long-reply",
    ],
)
def test_peer_fields_parse(parser, fields, ok):
    assert (parser(fields) is not None) is ok


CUT = "\n[The reply was cut: it was too long.]"


@pytest.mark.parametrize(
    ("text", "parts", "cut"),
    [
        ("word\n" * 15_000, 4, False),
        ('"' * 200_000, 4, True),
        ("\U0001f600" * 7_000, 2, False),
        ("  \n ", 1, False),
        ("\u200c\u200d", 1, False),
        ("a\x00b\u202ec\r\nd\ud800", 1, False),
    ],
    ids=["long-ascii", "all-quotes", "four-byte", "empty", "joiners-only", "blocked"],
)
def test_agent_parts_fit_the_record_cap(text, parts, cut):
    got = agent_parts(text)
    assert len(got) == parts and got[-1].endswith(CUT) is cut
    for part in got:
        fields = reply_fields(part, HEX, HEX)
        assert parse_agent(fields) is not None
        assert len(canonical_bytes(fields)) < MAX_RECORD_BYTES


def test_agent_parts_keep_indentation_and_are_never_blank():
    first = "x" * 23_000
    indented = "    " + "y" * 2_000
    assert agent_parts(f"{first}\n{indented}") == [first, indented]
    spaced = agent_parts("a" + " " * 60_000 + "b")
    assert len(spaced) == 2 and all(part.strip() for part in spaced)
