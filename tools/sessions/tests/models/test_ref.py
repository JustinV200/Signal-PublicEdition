"""Tests for model strings: which source each names, and the shape of other sources' ids."""

import pytest

from claude_sessions.models import ModelRef, ModelRefused, Source, parse_ref


@pytest.mark.parametrize(
    ("text", "model", "stored"),
    [
        (None, None, None),
        ("", None, None),
        ("opus[1m]", "opus[1m]", "opus[1m]"),
        ("claude/opus", "opus", "opus"),
        ("default", "default", "default"),
        (
            "us.anthropic.claude-opus-4-1-v1:0",
            "us.anthropic.claude-opus-4-1-v1:0",
            "us.anthropic.claude-opus-4-1-v1:0",
        ),
        ("claude-opus-4-1@20250805", "claude-opus-4-1@20250805", "claude-opus-4-1@20250805"),
        (" CLAUDE/ opus ", "opus", "opus"),
        ("hf.co/x/y", "hf.co/x/y", "hf.co/x/y"),
    ],
)
def test_claude_names_round_trip(text, model, stored) -> None:
    ref = parse_ref(text)

    assert ref == ModelRef(Source.CLAUDE, model)
    assert ref.stored == stored


def test_local_id_with_slash_and_colon() -> None:
    ref = parse_ref("local/hf.co/x/y:Q4_K_M")

    assert ref == ModelRef(Source.LOCAL, "hf.co/x/y:Q4_K_M")
    assert ref.stored == "local/hf.co/x/y:Q4_K_M"


@pytest.mark.parametrize(
    "model",
    [
        "example-9b@q4_k_m",  # An LM Studio variant.
        "/home/me/My Models/x.gguf",  # llama.cpp, by path.
        r"C:\models\x.gguf",
        "D:/models/x.gguf",
        r"\\server\share\x.gguf",
    ],
)
def test_local_ids_that_servers_use(model) -> None:
    ref = parse_ref(f"local/{model}")

    assert ref == ModelRef(Source.LOCAL, model)
    assert parse_ref(ref.stored) == ref


@pytest.mark.parametrize(
    "text",
    [
        "claude/local/x",
        "claude/codex/x",
        "claude/ local/x",
        "local/",
        "local/-x",
        "local/a b",
        "local/a/../b",
        "codex/a//b",
        "codex/" + "a" * 129,
        "claude/",
        "a" * 201,
        "opus 4",
        "\u200blocal/x",
        "\ufefflocal/x",
        "\u2060local/x",
        "\u00adlocal/x",
        "\u202elocal/x",
        "\0local/x",
        "local\uff0fx",
        "\u217cocal/x",
        "local/\u217c",
        # A path gets no way round the rules, and only a local id may be one.
        "local//models/\u200bx.gguf",
        "local//models/\u0445.gguf",
        "local//models/x\n.gguf",
        "local//" + "a" * 512,
        "local/models\\x.gguf",
        "codex//models/x.gguf",
        r"codex/C:\models\x.gguf",
    ],
)
def test_bad_ids_refused(text) -> None:
    with pytest.raises(ModelRefused):
        parse_ref(text)


@pytest.mark.parametrize("char", ["\u200b", "\u202e", "\0", "\uff0f", "\u217c"])
def test_a_bad_character_is_named_by_its_code_only(char) -> None:
    with pytest.raises(ModelRefused) as refusal:
        parse_ref(f"local{char}/x")

    assert f"U+{ord(char):04X}" in str(refusal.value)
    assert char not in str(refusal.value)
