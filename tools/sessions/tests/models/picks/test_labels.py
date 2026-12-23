"""A model's name in words: the table in the models design, section 1."""

import pytest

from claude_sessions.models import label, parse_ref


@pytest.mark.parametrize(
    ("ref", "words"),
    [
        ("fable", "Fable"),
        ("haiku", "Haiku"),
        ("opus[1m]", "Opus, 1M context"),
        ("sonnet[1m]", "Sonnet, 1M context"),
        ("claude-opus-5-6[1m]", "Opus 5.6, 1M context"),
        ("claude-opus-5-6", "Opus 5.6"),
        ("claude-haiku-5-5-20261001", "Haiku 5.5"),
        ("default", "Claude's default"),
        (None, "Claude's default"),
        ("best", "Best available"),
        ("opusplan", "Opus to plan, Sonnet to work"),
        ("local/example-27b", "example-27b, local"),
        ("local/org/name", "org/name, local"),
        ("local//home/me/models/example-27b-q4.gguf", "example-27b-q4.gguf, local"),
        ("local/C:\\models\\example-27b-q4.gguf", "example-27b-q4.gguf, local"),
        ("local/\\\\host\\share\\m.gguf", "m.gguf, local"),
    ],
)
def test_labels(ref: str | None, words: str) -> None:
    assert label(parse_ref(ref)) == words
